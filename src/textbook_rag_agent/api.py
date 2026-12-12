"""HTTP API and a small web page for asking the textbook questions.

Run it:
    uv run uvicorn textbook_rag_agent.api:create_app --factory

Design notes:
- `create_app(answerer)` takes the answering function as an argument. The
  server builds the real one (Gemini + search index) once at startup; tests
  pass a fake, so they need no API key, no index and no network.
- Endpoints are plain `def`, not `async def`: the model call and the search
  block. FastAPI runs plain endpoints in a thread pool, so one slow answer
  doesn't stop the server from answering /health.
- A lock answers one question at a time. This is a demo on the Gemini free
  tier (a few requests per minute, 20 per day), not a server built to scale.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from importlib.resources import files
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from textbook_rag_agent.answer import AnswerRecord
from textbook_rag_agent.book import CONCEPTS_OF_BIOLOGY, Book
from textbook_rag_agent.llm import LLMError, QuotaExhausted

AskMode = Literal["rag", "agent"]
# (question, mode) -> answer. The only thing the API needs from the rest of
# the system.
Answerer = Callable[[str, AskMode], AnswerRecord]


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    mode: AskMode = "rag"


class StepOut(BaseModel):
    tool: str
    args: dict[str, Any]
    ok: bool


class AskResponse(BaseModel):
    answer: str
    # Printed page numbers: the ones a student sees in the book.
    cited_pages: list[int]
    mode: AskMode
    latency_s: float
    llm_calls: int
    steps: list[StepOut]  # the agent's searches and page reads; empty in RAG mode


@dataclass(frozen=True)
class LiveQuestion:
    """A question from a user: an id and the text, nothing to grade against."""

    id: str
    question: str


def create_app(answerer: Answerer | None = None, book: Book = CONCEPTS_OF_BIOLOGY) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if answerer is not None:
            app.state.answer = answerer
            yield
            return
        with _real_answerer(book) as real:
            app.state.answer = real
            yield

    app = FastAPI(title="textbook-rag-agent", lifespan=lifespan)
    lock = threading.Lock()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/ask")
    def ask(req: AskRequest, request: Request) -> AskResponse:
        with lock:
            try:
                rec = request.app.state.answer(req.question, req.mode)
            except QuotaExhausted as e:
                raise HTTPException(
                    503, "The model's free daily quota is used up. Try again later."
                ) from e
            except LLMError as e:
                raise HTTPException(502, "The model call failed. Try again.") from e
        return AskResponse(
            answer=rec.answer,
            cited_pages=sorted({book.printed_page(p) for p in rec.cited_pages}),
            mode=req.mode,
            latency_s=round(rec.latency_s, 2),
            llm_calls=rec.llm_calls,
            # final_answer's arguments repeat the answer itself, so it's left out.
            steps=[
                StepOut(tool=s.tool, args=s.args, ok=s.ok)
                for s in rec.steps
                if s.tool != "final_answer"
            ],
        )

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return files("textbook_rag_agent").joinpath("static/index.html").read_text("utf-8")

    return app


@contextmanager
def _real_answerer(book: Book) -> Iterator[Answerer]:
    """Gemini + the search index, built once and shared by all requests."""
    # Imported here so tests of the API never load the embedding model.
    from textbook_rag_agent.agent import pages_by_number, run_agent
    from textbook_rag_agent.answer import answer_rag
    from textbook_rag_agent.book import read_pages
    from textbook_rag_agent.chunk import ChunkConfig
    from textbook_rag_agent.config import load_settings
    from textbook_rag_agent.index import DEFAULT_EMBEDDING, IndexConfig, Retriever
    from textbook_rag_agent.llm import GeminiLLM

    s = load_settings()
    llm = GeminiLLM(
        api_key=s.gemini_api_key,
        model=s.answer_model,
        timeout_s=s.timeout_s,
        min_interval_s=s.min_interval_s,
    )
    retriever = Retriever(IndexConfig(embedding_model=DEFAULT_EMBEDDING, chunking=ChunkConfig()))
    pages = pages_by_number(read_pages(book))

    def answer(question: str, mode: AskMode) -> AnswerRecord:
        q = LiveQuestion(id=f"live-{uuid.uuid4().hex[:8]}", question=question)
        if mode == "agent":
            return run_agent(llm, q, search=retriever.search, book=book, pages=pages)
        return answer_rag(llm, q, search=retriever.search, book=book)

    try:
        yield answer
    finally:
        retriever.close()
