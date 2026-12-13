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
- Each question goes: answer cache -> visitor limit -> daily budget -> model.
  A cached answer costs no quota, so it skips both limits.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from importlib.resources import files
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from textbook_rag_agent.answer import AnswerRecord
from textbook_rag_agent.book import CONCEPTS_OF_BIOLOGY, Book
from textbook_rag_agent.cache import AnswerCache
from textbook_rag_agent.limits import DailyBudget, VisitorLimit
from textbook_rag_agent.llm import LLMError, QuotaExhausted

AskMode = Literal["rag", "agent"]
# (question, mode) -> answer. The only thing the API needs from the rest of
# the system.
Answerer = Callable[[str, AskMode], AnswerRecord]

DAILY_LIMIT_TEXT = (
    "Today's free demo quota is used up. Questions asked before still work, or "
    "run the project locally with your own key."
)
VISITOR_LIMIT_TEXT = "You've used your live questions for today. Questions asked before still work."


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    mode: AskMode = "rag"


class StepOut(BaseModel):
    tool: str
    args: dict[str, Any]
    ok: bool


class CachedFrom(BaseModel):
    kind: Literal["exact", "semantic"]
    matched_question: str
    similarity: float


class AskResponse(BaseModel):
    answer: str
    # Printed page numbers: the ones a student sees in the book.
    cited_pages: list[int]
    mode: AskMode
    latency_s: float
    llm_calls: int  # 0 when the answer came from the cache
    steps: list[StepOut]  # the agent's searches and page reads; empty in RAG mode
    cached: CachedFrom | None = None


class StatusResponse(BaseModel):
    live_calls_left_today: int | None  # None: no daily limit
    cached_answers: int


@dataclass
class Guards:
    """Quota protection. Each part is optional: None switches it off."""

    budget: DailyBudget | None = None
    visitors: VisitorLimit | None = None
    trust_proxy: bool = False  # read the visitor's address from X-Forwarded-For


@dataclass
class Services:
    answer: Answerer
    cache: AnswerCache | None = None
    guards: Guards = field(default_factory=Guards)


@dataclass(frozen=True)
class LiveQuestion:
    """A question from a user: an id and the text, nothing to grade against."""

    id: str
    question: str


def create_app(
    answerer: Answerer | None = None,
    book: Book = CONCEPTS_OF_BIOLOGY,
    cache: AnswerCache | None = None,
    guards: Guards | None = None,
) -> FastAPI:
    """With `answerer`, use exactly the parts given (tests). Without, build the real server."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if answerer is not None:
            app.state.svc = Services(answerer, cache, guards or Guards())
            yield
            return
        with _real_services(book) as svc:
            app.state.svc = svc
            yield

    app = FastAPI(title="textbook-rag-agent", lifespan=lifespan)
    lock = threading.Lock()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/status")
    def status(request: Request) -> StatusResponse:
        svc: Services = request.app.state.svc
        budget = svc.guards.budget
        return StatusResponse(
            live_calls_left_today=None if budget is None else budget.remaining(),
            cached_answers=0 if svc.cache is None else len(svc.cache),
        )

    @app.post("/ask")
    def ask(req: AskRequest, request: Request) -> AskResponse:
        svc: Services = request.app.state.svc
        with lock:
            if svc.cache is not None and (hit := svc.cache.get(req.question, req.mode)):
                return AskResponse(
                    **hit.payload,
                    mode=req.mode,
                    latency_s=0.0,
                    llm_calls=0,
                    cached=CachedFrom(
                        kind=hit.kind,
                        matched_question=hit.matched_question,
                        similarity=hit.similarity,
                    ),
                )

            g = svc.guards
            visitor = _visitor(request, g.trust_proxy)
            if g.visitors is not None and not g.visitors.try_take(visitor):
                raise HTTPException(429, VISITOR_LIMIT_TEXT)
            if g.budget is not None and g.budget.remaining() <= 0:
                _give_back(g, visitor)
                raise HTTPException(503, DAILY_LIMIT_TEXT)

            try:
                rec = svc.answer(req.question, req.mode)
            except QuotaExhausted as e:
                if g.budget is not None:
                    g.budget.exhaust()
                _give_back(g, visitor)
                raise HTTPException(
                    503, "The model's free daily quota is used up. Try again later."
                ) from e
            except LLMError as e:
                if g.budget is not None:
                    g.budget.spend(1)  # a failed call may still count against the quota
                _give_back(g, visitor)
                raise HTTPException(502, "The model call failed. Try again.") from e

            if g.budget is not None:
                g.budget.spend(rec.llm_calls)
            payload = {
                "answer": rec.answer,
                "cited_pages": sorted({book.printed_page(p) for p in rec.cited_pages}),
                # final_answer's arguments repeat the answer itself, so it's left out.
                "steps": [
                    {"tool": s.tool, "args": s.args, "ok": s.ok}
                    for s in rec.steps
                    if s.tool != "final_answer"
                ],
            }
            if svc.cache is not None:
                svc.cache.put(req.question, req.mode, payload)
        return AskResponse(
            **payload,
            mode=req.mode,
            latency_s=round(rec.latency_s, 2),
            llm_calls=rec.llm_calls,
        )

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return files("textbook_rag_agent").joinpath("static/index.html").read_text("utf-8")

    return app


def _visitor(request: Request, trust_proxy: bool) -> str:
    """The visitor's address, used only to count questions; never stored on disk.

    Behind a proxy every request comes from the proxy, so the real address is
    the first entry of X-Forwarded-For. A visitor can fake that header, which
    only gets them around their own per-visitor limit: the daily budget still
    caps the total.
    """
    if trust_proxy:
        first = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


def _give_back(g: Guards, visitor: str) -> None:
    if g.visitors is not None:
        g.visitors.give_back(visitor)


@contextmanager
def _real_services(book: Book) -> Iterator[Services]:
    """Gemini, the search index, the cache and the limits, built once at startup."""
    # Imported here so tests of the API never load the embedding model.
    from textbook_rag_agent.agent import (
        AGENT_SYSTEM,
        MAX_STEPS,
        PREFETCH_PROMPT,
        TOOLS,
        pages_by_number,
        run_agent,
    )
    from textbook_rag_agent.answer import ANSWER_SYSTEM, RAG_PROMPT, answer_rag
    from textbook_rag_agent.book import read_pages
    from textbook_rag_agent.cache import DEFAULT_THRESHOLD, version_key
    from textbook_rag_agent.chunk import ChunkConfig
    from textbook_rag_agent.config import load_serve_settings, load_settings
    from textbook_rag_agent.index import DEFAULT_EMBEDDING, IndexConfig, Retriever
    from textbook_rag_agent.llm import GeminiLLM

    s = load_settings()
    serve = load_serve_settings()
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

    cache = None
    if serve.cache_path is not None:
        # Everything that changes an answer is in the version: change the
        # model, a prompt, the tools, the index or the book, and old answers
        # stop matching.
        version = version_key(
            s.answer_model,
            ANSWER_SYSTEM,
            RAG_PROMPT,
            AGENT_SYSTEM,
            PREFETCH_PROMPT,
            repr(TOOLS),
            str(MAX_STEPS),
            retriever.cfg.name(),
            book.sha256,
            repr(book.chapters),
        )
        cache = AnswerCache(
            serve.cache_path,
            version,
            embed=retriever.similarity,
            threshold=serve.cache_threshold or DEFAULT_THRESHOLD,
        )
    guards = Guards(
        budget=None if serve.daily_calls is None else DailyBudget(serve.daily_calls),
        visitors=(
            None
            if serve.questions_per_visitor is None
            else VisitorLimit(serve.questions_per_visitor)
        ),
        trust_proxy=serve.trust_proxy,
    )
    try:
        yield Services(answer, cache, guards)
    finally:
        if cache is not None:
            cache.close()
        retriever.close()
