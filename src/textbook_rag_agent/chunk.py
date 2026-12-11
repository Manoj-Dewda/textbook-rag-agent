"""Cutting the book into chunks: the units that search returns.

Version 1 is the simplest common strategy: fixed-size windows of words with
overlap. Text runs on across page breaks (a sentence can start on one page and
end on the next), so each chapter is treated as one stream of words, and each
chunk remembers every page its words came from.

Why overlap: a fact cut in half at a chunk boundary still appears whole in the
neighbouring chunk.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, Field

from textbook_rag_agent.book import Page


class Chunk(BaseModel):
    id: str  # stable: "<book>:<chapter>:<n>"
    book: str
    chapter: str
    pages: tuple[int, ...]  # PDF pages this chunk's words come from, in order
    text: str


class ChunkConfig(BaseModel):
    size: int = Field(default=200, ge=20, description="words per chunk")
    overlap: int = Field(default=50, ge=0, description="words shared with the next chunk")

    def label(self) -> str:
        return f"w{self.size}o{self.overlap}"


def chunk_pages(pages: Sequence[Page], cfg: ChunkConfig) -> list[Chunk]:
    if cfg.overlap >= cfg.size:
        raise ValueError("overlap must be smaller than size")
    chunks: list[Chunk] = []
    by_chapter: dict[tuple[str, str], list[Page]] = {}
    for p in pages:
        by_chapter.setdefault((p.book, p.chapter), []).append(p)

    for (book, chapter), ch_pages in by_chapter.items():
        # One stream of (word, page) pairs for the whole chapter.
        words = [(w, p.page) for p in ch_pages for w in p.text.split()]
        step = cfg.size - cfg.overlap
        start = 0
        while start < len(words):
            window = words[start : start + cfg.size]
            # Skip a short tail that is already fully inside the previous chunk.
            if chunks and start > 0 and len(window) <= cfg.overlap:
                break
            chunks.append(
                Chunk(
                    id=f"{book}:{chapter}:{len(chunks)}",
                    book=book,
                    chapter=chapter,
                    pages=tuple(dict.fromkeys(pg for _, pg in window)),
                    text=" ".join(w for w, _ in window),
                )
            )
            start += step
    return chunks
