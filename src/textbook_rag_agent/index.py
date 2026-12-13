"""Embedding chunks and searching them with Qdrant.

Qdrant runs in "local mode": inside this process, saved to a folder, no
server. The same code works against a Qdrant server later by changing the
client constructor.

Each index lives in its own folder named after its settings (embedding model
and chunking), so experiments never overwrite each other, and a search can
never silently use chunks built with different settings than it expects.
"""

from __future__ import annotations

import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from textbook_rag_agent.chunk import Chunk, ChunkConfig

INDEX_ROOT = Path("data/index")
COLLECTION = "chunks"
# Chosen by measurement: docs/decisions/0006-embedding-model.md
DEFAULT_EMBEDDING = "google/embeddinggemma-300m"


class IndexConfig(BaseModel):
    embedding_model: str = DEFAULT_EMBEDDING
    chunking: ChunkConfig = ChunkConfig()
    # Off only for the experiment that measures what the prefixes are worth.
    use_prefixes: bool = True

    def name(self) -> str:
        model = re.sub(r"[^a-z0-9]+", "-", self.embedding_model.lower().split("/")[-1])
        return f"{model}__{self.chunking.label()}" + ("" if self.use_prefixes else "__noprefix")


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float  # cosine similarity: higher is closer


# Some models were trained with a prefix telling them whether a text is a
# question or a passage, and score worse without it. fastembed's query_embed /
# passage_embed do NOT add these (checked in its source, version 0.9.1), so
# we add them here, as each model's documentation specifies.
_QWEN3 = (
    "Instruct: Given a student's question, retrieve textbook passages that answer it\nQuery:",
    "",
)
PREFIXES: dict[str, tuple[str, str]] = {  # model -> (query prefix, passage prefix)
    "intfloat/multilingual-e5-large": ("query: ", "passage: "),
    "google/embeddinggemma-300m": ("task: search result | query: ", "title: none | text: "),
    "Qwen/Qwen3-Embedding-0.6B": _QWEN3,
    "Qwen/Qwen3-Embedding-0.6B-Q": _QWEN3,
}


# For comparing two questions with each other (the answer cache), not for
# search. Chosen by measurement: docs/decisions/0010-answer-cache.md
SIMILARITY_PREFIXES: dict[str, str] = {
    "google/embeddinggemma-300m": "task: sentence similarity | query: ",
}


class Embedder:
    """Wraps fastembed, adding each model's query/passage prefixes."""

    def __init__(
        self, model: str, use_prefixes: bool = True, cache_dir: Path = Path("data/models")
    ) -> None:
        from fastembed import TextEmbedding  # slow import; only when needed

        self.model = model
        self.query_prefix, self.passage_prefix = (
            PREFIXES.get(model, ("", "")) if use_prefixes else ("", "")
        )
        self._m = TextEmbedding(model_name=model, cache_dir=str(cache_dir))

    def passages(self, texts: Sequence[str]) -> list[list[float]]:
        texts = [self.passage_prefix + t for t in texts]
        return [v.tolist() for v in self._m.passage_embed(texts, batch_size=8)]

    def query(self, text: str) -> list[float]:
        return self.embed(text, self.query_prefix)

    def embed(self, text: str, prefix: str) -> list[float]:
        """One text with any prefix: used to compare questions for the answer cache."""
        return next(iter(self._m.query_embed(prefix + text))).tolist()

    def similarity(self, text: str) -> list[float]:
        """Embedding for comparing two questions (answer cache, decision 0010)."""
        return self.embed(text, SIMILARITY_PREFIXES.get(self.model, self.query_prefix))


def _client(path: Path):
    from qdrant_client import QdrantClient

    return QdrantClient(path=str(path))


def build_index(chunks: Sequence[Chunk], cfg: IndexConfig, log=print) -> Path:
    from qdrant_client import models

    path = INDEX_ROOT / cfg.name()
    emb = Embedder(cfg.embedding_model, cfg.use_prefixes)
    start = time.perf_counter()
    vectors = emb.passages([c.text for c in chunks])
    log(f"embedded {len(chunks)} chunks in {time.perf_counter() - start:.1f}s")

    client = _client(path)
    try:
        if client.collection_exists(COLLECTION):
            client.delete_collection(COLLECTION)
        client.create_collection(
            COLLECTION,
            vectors_config=models.VectorParams(
                size=len(vectors[0]), distance=models.Distance.COSINE
            ),
        )
        client.upsert(
            COLLECTION,
            points=[
                models.PointStruct(id=i, vector=v, payload=c.model_dump(mode="json"))
                for i, (c, v) in enumerate(zip(chunks, vectors, strict=True))
            ],
        )
    finally:
        client.close()
    (path / "config.json").write_text(cfg.model_dump_json(indent=2) + "\n", "utf-8")
    return path


class Retriever:
    def __init__(self, cfg: IndexConfig) -> None:
        path = INDEX_ROOT / cfg.name()
        if not (path / "config.json").exists():
            raise FileNotFoundError(f"no index at {path}; build it with `textbook-rag-agent index`")
        self.cfg = cfg
        self._emb = Embedder(cfg.embedding_model, cfg.use_prefixes)
        self._client = _client(path)

    def search(self, query: str, k: int = 5) -> list[Hit]:
        res = self._client.query_points(
            COLLECTION, query=self._emb.query(query), limit=k, with_payload=True
        )
        return [Hit(Chunk.model_validate(p.payload), p.score) for p in res.points]

    def similarity(self, text: str) -> list[float]:
        return self._emb.similarity(text)

    def close(self) -> None:
        self._client.close()
