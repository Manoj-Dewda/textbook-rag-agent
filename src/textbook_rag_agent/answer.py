"""Answering questions.

Two modes:
- closed_book: the model gets only the question (phase 1 baseline).
- rag: the model also gets the top-k retrieved chunks, labelled with printed
  page numbers, and must return the pages it used (structured output).
Both modes use the same system prompt, so the retrieved text is the only
thing that changes between them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, Field, ValidationError

from textbook_rag_agent.book import Book
from textbook_rag_agent.evalset import EvalQuestion
from textbook_rag_agent.index import Hit
from textbook_rag_agent.llm import LLM, LLMError, QuotaExhausted
from textbook_rag_agent.results import append_record, read_records


class Question(Protocol):
    """What answering needs from a question: an id and the text.

    EvalQuestion fits, and so does a live question from the API, which has
    no reference answer or source pages.
    """

    @property
    def id(self) -> str: ...

    @property
    def question(self) -> str: ...


ANSWER_SYSTEM = """\
You are a study assistant for school students. You answer questions about the
textbook "Concepts of Biology" (OpenStax): chapter 3, "Cell Structure and
Function", and chapter 5, "Photosynthesis".

Rules:
- Answer in the same language and script as the question. If the question is
  Hindi written in English letters, answer the same way.
- Keep the answer short and clear: 1 to 4 sentences, at a school student's level.
- If the textbook does not cover the question, say plainly that the textbook
  does not give this information. Do not answer from general knowledge.
"""


class MixedRunError(RuntimeError):
    """A results file already holds answers from a different model."""


class Mode(StrEnum):
    CLOSED_BOOK = "closed_book"
    RAG = "rag"
    AGENT = "agent"


class AnswerRecord(BaseModel):
    id: str
    mode: Mode
    model: str
    question: str
    answer: str
    latency_s: float
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    # RAG only. All page numbers here are PDF pages (see data/README.md).
    retrieved: list[RetrievedChunk] = []
    cited_pages: list[int] = []
    # Agent only: the tool calls it made, and how many LLM requests it used.
    steps: list[Step] = []
    llm_calls: int = 1


class RetrievedChunk(BaseModel):
    chunk_id: str
    pages: list[int]
    score: float


class Step(BaseModel):
    """One agent tool call, kept in the answer's trace."""

    tool: str
    args: dict[str, Any]
    ok: bool
    result: str  # shortened


AnswerRecord.model_rebuild()


def answer_closed_book(llm: LLM, q: Question) -> AnswerRecord:
    r = llm.generate(system=ANSWER_SYSTEM, prompt=q.question)
    return AnswerRecord(
        id=q.id,
        mode=Mode.CLOSED_BOOK,
        model=r.model,
        question=q.question,
        answer=r.text,
        latency_s=r.latency_s,
        input_tokens=r.input_tokens,
        output_tokens=r.output_tokens,
        thinking_tokens=r.thinking_tokens,
    )


# ------------------------------------------------------------------- RAG


class RagOutput(BaseModel):
    """What the model must return in RAG mode (structured output)."""

    answer: str = Field(description="The answer for the student.")
    cited_pages: list[int] = Field(
        description="The page numbers of the excerpts the answer is based on. "
        "Empty if the excerpts don't contain the answer."
    )


RAG_PROMPT = """\
Textbook excerpts. A marker like [p. 70] shows the printed page the text after
it comes from:

{excerpts}

Answer the question using only these excerpts, following your rules. List in
cited_pages the page numbers your answer is based on, read from the markers
just before the sentences you used. If the excerpts don't contain the answer,
say the textbook doesn't give this information, and leave cited_pages empty.

The excerpts are in English, but write your whole answer, including any
"not in the textbook" reply, in the language and script of the question:
Devanagari for a question in Devanagari, English letters for Hindi written in
English letters.

Question: {question}
"""


def format_excerpts(hits: Sequence[Hit], book: Book) -> str:
    def label(page: int) -> str:
        return f"p. {book.printed_page(page)}"

    return "\n\n".join(
        f"Excerpt {i}: {h.chunk.text_with_page_markers(label)}" for i, h in enumerate(hits, start=1)
    )


def answer_rag(
    llm: LLM, q: Question, search: Callable[[str, int], list[Hit]], book: Book, k: int = 5
) -> AnswerRecord:
    hits = search(q.question, k)
    prompt = RAG_PROMPT.format(excerpts=format_excerpts(hits, book), question=q.question)
    r = llm.generate(system=ANSWER_SYSTEM, prompt=prompt, json_schema=RagOutput.model_json_schema())
    try:
        out = RagOutput.model_validate_json(r.text)
    except ValidationError as e:
        raise LLMError(f"answer for {q.id} was not valid JSON: {e}") from e
    return AnswerRecord(
        id=q.id,
        mode=Mode.RAG,
        model=r.model,
        question=q.question,
        answer=out.answer.strip(),
        latency_s=r.latency_s,
        input_tokens=r.input_tokens,
        output_tokens=r.output_tokens,
        thinking_tokens=r.thinking_tokens,
        retrieved=[
            RetrievedChunk(chunk_id=h.chunk.id, pages=list(h.chunk.pages), score=round(h.score, 4))
            for h in hits
        ],
        # The model cites printed pages; store PDF pages, like everything else.
        cited_pages=sorted({p + book.page_offset for p in out.cited_pages}),
    )


# ---------------------------------------------------------------- runner


def run_answers(
    llm: LLM,
    questions: Iterable[EvalQuestion],
    out: Path,
    log=print,
    answer: Callable[[LLM, EvalQuestion], AnswerRecord] = answer_closed_book,
) -> tuple[int, int]:
    """Answer every question not already in `out`. Returns (answered, failed).

    One failure doesn't stop the run: it's logged and skipped, and the next
    run retries it. A used-up daily quota stops the run.
    """
    saved = list(read_records(out, AnswerRecord))
    other = {r.model for r in saved} - {llm.model}
    if other:
        # Mixing models would make the scores meaningless: refuse.
        raise MixedRunError(
            f"{out} already has answers from {sorted(other)}, not {llm.model}. "
            "Use a new --run name, or delete the file to start over."
        )
    done = {r.id for r in saved}
    answered = failed = 0
    for q in questions:
        if q.id in done:
            continue
        try:
            rec = answer(llm, q)
        except QuotaExhausted as e:
            failed += 1
            log(f"  STOPPED at {q.id}: {e}. Run the same command again after the reset.")
            break
        except LLMError as e:
            failed += 1
            log(f"  FAILED {q.id}: {e}")
            continue
        append_record(out, rec)
        answered += 1
        log(f"  {q.id} ({rec.latency_s:.1f}s)")
    return answered, failed
