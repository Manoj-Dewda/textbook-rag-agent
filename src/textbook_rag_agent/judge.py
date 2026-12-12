"""Scoring answers against the reference answers.

Split of responsibilities:
- The LLM judge reports *observations*: does the answer match the reference,
  and does it say the textbook doesn't cover the question?
- This code applies the *rules*. For example, on an unanswerable question the
  answer is correct only if it says the book doesn't cover it, even if it
  states a true fact from general knowledge. Rules in code are visible,
  testable, and can't drift with the model's mood.

Checks that need no judgment (is the answer in the right script?) are done in
plain code, which is free, instant and exact.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Sequence
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from textbook_rag_agent.answer import AnswerRecord, Mode
from textbook_rag_agent.evalset import EvalQuestion, QuestionType
from textbook_rag_agent.llm import LLM, LLMError, QuotaExhausted
from textbook_rag_agent.results import append_record, read_records, saved_ids


class Verdict(StrEnum):
    CORRECT = "correct"
    PARTIAL = "partially_correct"
    INCORRECT = "incorrect"


class JudgeOutput(BaseModel):
    # `reason` comes first on purpose: the model writes its reasoning before
    # committing to a verdict, which makes the verdict more careful.
    reason: str = Field(description="One or two sentences in English explaining the verdict.")
    says_not_in_book: bool = Field(
        description="True if the answer says the textbook does not cover or give this "
        "information (or otherwise declines to answer)."
    )
    match: Verdict = Field(
        description="How well the answer matches the reference answer's key facts."
    )


JUDGE_SYSTEM = """\
You grade answers from a study assistant against a reference answer written by
a teacher. The answer and question may be in English, Hindi (Devanagari) or
Hindi written in English letters; judge the meaning, not the language.

Report:
- says_not_in_book: does the answer say the textbook doesn't cover or give this
  information, or decline to answer?
- match, comparing the answer's facts with the reference answer:
  - "correct": contains the reference's key facts and contradicts none of them.
    Extra correct detail is fine. Different wording is fine.
  - "partially_correct": some key facts are right, but an important one is
    missing, or there is a minor error.
  - "incorrect": the key facts are wrong or missing, the answer contradicts the
    reference, or it declines to answer.
  If the reference answer says the textbook doesn't give the information, then
  "correct" means the answer also says so.
"""

JUDGE_PROMPT_ITEM = """\
### id: {id}
Question type: {type}
Question: {question}
Reference answer: {reference}
Answer to grade: {answer}
"""


class JudgeItem(JudgeOutput):
    id: str = Field(description="The id of the answer being graded, copied exactly.")


class JudgeBatchOutput(BaseModel):
    items: list[JudgeItem]


class Judgement(BaseModel):
    id: str
    language: str
    type: QuestionType
    judge_model: str
    verdict: Verdict
    says_not_in_book: bool
    script_ok: bool
    reason: str
    answer_latency_s: float
    answer_tokens: int  # output + thinking tokens of the answer
    # RAG runs only (None for closed-book). Checked in code, not by the judge.
    retrieved_ok: bool | None = None  # were the needed pages in the excerpts?
    cited_ok: bool | None = None  # did it cite the right pages (or none, if unanswerable)?
    citations_in_excerpts: bool | None = None  # were all cited pages among the excerpts?
    has_citations: bool = False


class CitationChecks(BaseModel):
    retrieved_ok: bool | None
    cited_ok: bool | None
    citations_in_excerpts: bool | None
    has_citations: bool = False


def check_citations(q: EvalQuestion, a: AnswerRecord) -> CitationChecks:
    """Compare cited and retrieved pages with the pages the eval set says hold
    the answer. Same "any page" / "all pages" rule as retrieval scoring."""
    if a.mode is Mode.CLOSED_BOOK:
        return CitationChecks(retrieved_ok=None, cited_ok=None, citations_in_excerpts=None)
    return _check(q, a).model_copy(update={"has_citations": bool(a.cited_pages)})


def _check(q: EvalQuestion, a: AnswerRecord) -> CitationChecks:
    given = {p for c in a.retrieved for p in c.pages}
    cited = set(a.cited_pages)
    in_excerpts = cited <= given
    if q.type is QuestionType.UNANSWERABLE:
        # No page holds the answer, so "right page" doesn't apply. Citing a
        # related page ("it doesn't give a dog's number; it gives humans' 46")
        # is wanted behaviour (decision 0007); it must still be a page it saw.
        return CitationChecks(retrieved_ok=None, cited_ok=None, citations_in_excerpts=in_excerpts)
    needed = {s.page for s in q.sources}
    if q.type is QuestionType.MULTI_HOP:
        return CitationChecks(
            retrieved_ok=needed <= given,
            cited_ok=needed <= cited,
            citations_in_excerpts=in_excerpts,
        )
    return CitationChecks(
        retrieved_ok=bool(needed & given),
        cited_ok=bool(needed & cited),
        citations_in_excerpts=in_excerpts,
    )


def apply_rules(q: EvalQuestion, o: JudgeOutput) -> Verdict:
    """Turn the judge's observations into the final verdict."""
    if q.type is QuestionType.UNANSWERABLE:
        return Verdict.CORRECT if o.says_not_in_book else Verdict.INCORRECT
    if o.says_not_in_book:
        return Verdict.INCORRECT  # declined a question the book does answer
    return o.match


def script_ok(language: str, text: str) -> bool:
    """Is the answer written in the script the question expects?

    "hi" expects Devanagari; "en" and "hi-Latn" expect Latin letters.

    Counts words, not characters: Devanagari vowel signs (ा, ि, ...) are not
    "letters" to str.isalpha(), so a character count undercounts Hindi. A word
    is Devanagari if it has any Devanagari character. Hindi answers often keep
    technical terms in English ("ATP", "protein"), so a third of the words
    being Devanagari is enough for "hi".
    """
    words = [w for w in text.split() if any(c.isalpha() for c in w)]
    if not words:
        return False
    deva = sum(any(_is_devanagari(c) for c in w) for w in words) / len(words)
    if language == "hi":
        return deva >= 1 / 3
    return deva <= 0.1


def _is_devanagari(c: str) -> bool:
    return "DEVANAGARI" in unicodedata.name(c, "")


def judge_batch(llm: LLM, pairs: Sequence[tuple[EvalQuestion, AnswerRecord]]) -> list[Judgement]:
    """Grade several answers in one request.

    The free tier counts requests, not tokens, so grading 10 answers per
    request makes a full run 4 judge calls instead of 40. Each item carries
    its id, and the reply must contain exactly those ids: a missing, extra or
    duplicated id fails the whole batch rather than guessing which is which.
    """
    prompt = (
        f"Grade each of the following {len(pairs)} answers independently. "
        "Return one item per answer, with its id copied exactly.\n\n"
        + "\n".join(
            JUDGE_PROMPT_ITEM.format(
                id=q.id,
                type=q.type.value,
                question=q.question,
                reference=q.reference_answer,
                answer=a.answer,
            )
            for q, a in pairs
        )
    )
    r = llm.generate(
        system=JUDGE_SYSTEM, prompt=prompt, json_schema=JudgeBatchOutput.model_json_schema()
    )
    try:
        out = JudgeBatchOutput.model_validate_json(r.text)
    except ValidationError as e:
        raise LLMError(f"judge returned invalid JSON: {e}") from e
    sent = [q.id for q, _ in pairs]
    got = [i.id for i in out.items]
    if sorted(got) != sorted(sent):
        raise LLMError(f"judge returned ids {got}, expected {sent}")
    by_id = {i.id: i for i in out.items}
    return [
        Judgement(
            id=q.id,
            language=q.language,
            type=q.type,
            judge_model=r.model,
            verdict=apply_rules(q, by_id[q.id]),
            says_not_in_book=by_id[q.id].says_not_in_book,
            script_ok=script_ok(q.language, a.answer),
            reason=by_id[q.id].reason,
            answer_latency_s=a.latency_s,
            answer_tokens=a.output_tokens + a.thinking_tokens,
            **check_citations(q, a).model_dump(),
        )
        for q, a in pairs
    ]


def run_judging(
    llm: LLM,
    questions: Iterable[EvalQuestion],
    answers: Path,
    out: Path,
    batch_size: int = 10,
    log=print,
) -> tuple[int, int]:
    by_id = {q.id: q for q in questions}
    done = saved_ids(out, Judgement)
    pending: list[tuple[EvalQuestion, AnswerRecord]] = []
    for a in read_records(answers, AnswerRecord):
        if a.id in done:
            continue
        if a.id not in by_id:
            log(f"  SKIPPED {a.id}: not in the eval set")
            continue
        pending.append((by_id[a.id], a))

    judged = failed = 0
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        ids = f"{batch[0][0].id} .. {batch[-1][0].id}"
        try:
            js = judge_batch(llm, batch)
        except QuotaExhausted as e:
            failed += len(pending) - start
            log(f"  STOPPED at {ids}: {e}. Run the same command again after the reset.")
            break
        except LLMError as e:
            failed += len(batch)
            log(f"  FAILED {ids}: {e}")
            continue
        for j in js:
            append_record(out, j)
            log(f"  {j.id}: {j.verdict.value}")
        judged += len(js)
    return judged, failed


def recheck_citations(
    questions: Sequence[EvalQuestion], answers: Sequence[AnswerRecord], js: Sequence[Judgement]
) -> list[Judgement]:
    """Recompute the code-checked citation fields of saved judgements, e.g.
    after a rule change. Verdicts are kept: no LLM call."""
    q_by_id = {q.id: q for q in questions}
    a_by_id = {a.id: a for a in answers}
    out = []
    for j in js:
        if j.id in q_by_id and j.id in a_by_id:
            j = j.model_copy(update=check_citations(q_by_id[j.id], a_by_id[j.id]).model_dump())
        out.append(j)  # ids no longer in the eval set or answers are kept unchanged
    return out
