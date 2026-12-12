"""Answering questions.

Phase 1 has one mode, closed-book: the model gets the question but no
textbook text. Phase 2 adds a mode with retrieved pages. Both modes share the
same instructions, so the retrieved text is the only thing that changes
between them, and any difference in score is caused by retrieval.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel

from textbook_rag_agent.evalset import EvalQuestion
from textbook_rag_agent.llm import LLM, LLMError, QuotaExhausted
from textbook_rag_agent.results import append_record, read_records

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


def answer_closed_book(llm: LLM, q: EvalQuestion) -> AnswerRecord:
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


def run_answers(
    llm: LLM, questions: Iterable[EvalQuestion], out: Path, log=print
) -> tuple[int, int]:
    """Answer every question not already in `out`. Returns (answered, failed).

    One failure doesn't stop the run: it's logged and skipped, and the next
    run retries it.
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
            rec = answer_closed_book(llm, q)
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
