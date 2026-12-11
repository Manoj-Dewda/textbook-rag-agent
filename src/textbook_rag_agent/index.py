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
DEFAULT_EMBEDDING = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"


class IndexConfig(BaseModel):
    embedding_model: str = DEFAULT_EMBEDDING
    chunking: ChunkConfig = ChunkConfig()

    def name(self) -> str:
        model = re.sub(r"[^a-z0-9]+", "-", self.embedding_model.lower().split("/")[-1])
        return f"{model}__{self.chunking.label()}"


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float  # cosine similarity: higher is closer


class Embedder:
    """Wraps fastembed. Queries and passages are embedded by separate methods
    because some models expect different prefixes for each ("query: ...")."""

    def __init__(self, model: str, cache_dir: Path = Path("data/models")) -> None:
        from fastembed import TextEmbedding  # slow import; only when needed

        self.model = model
        self._m = TextEmbedding(model_name=model, cache_dir=str(cache_dir))

    def passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self._m.passage_embed(list(texts), batch_size=16)]

    def query(self, text: str) -> list[float]:
        return next(iter(self._m.query_embed(text))).tolist()


def _client(path: Path):
    from qdrant_client import QdrantClient

    return QdrantClient(path=str(path))


def build_index(chunks: Sequence[Chunk], cfg: IndexConfig, log=print) -> Path:
    from qdrant_client import models

    path = INDEX_ROOT / cfg.name()
    emb = Embedder(cfg.embedding_model)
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
        self._emb = Embedder(cfg.embedding_model)
        self._client = _client(path)

    def search(self, query: str, k: int = 5) -> list[Hit]:
        res = self._client.query_points(
            COLLECTION, query=self._emb.query(query), limit=k, with_payload=True
        )
        return [Hit(Chunk.model_validate(p.payload), p.score) for p in res.points]

    def close(self) -> None:
        self._client.close()
