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
from collections.abc import Iterable
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from textbook_rag_agent.answer import AnswerRecord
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

JUDGE_PROMPT = """\
Question type: {type}
Question: {question}

Reference answer: {reference}

Answer to grade: {answer}
"""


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


def judge_one(llm: LLM, q: EvalQuestion, a: AnswerRecord) -> Judgement:
    prompt = JUDGE_PROMPT.format(
        type=q.type.value, question=q.question, reference=q.reference_answer, answer=a.answer
    )
    r = llm.generate(
        system=JUDGE_SYSTEM, prompt=prompt, json_schema=JudgeOutput.model_json_schema()
    )
    try:
        o = JudgeOutput.model_validate_json(r.text)
    except ValidationError as e:
        raise LLMError(f"judge returned invalid JSON for {q.id}: {e}") from e
    return Judgement(
        id=q.id,
        language=q.language,
        type=q.type,
        judge_model=r.model,
        verdict=apply_rules(q, o),
        says_not_in_book=o.says_not_in_book,
        script_ok=script_ok(q.language, a.answer),
        reason=o.reason,
        answer_latency_s=a.latency_s,
        answer_tokens=a.output_tokens + a.thinking_tokens,
    )


def run_judging(
    llm: LLM, questions: Iterable[EvalQuestion], answers: Path, out: Path, log=print
) -> tuple[int, int]:
    by_id = {q.id: q for q in questions}
    done = saved_ids(out, Judgement)
    judged = failed = 0
    for a in read_records(answers, AnswerRecord):
        if a.id in done:
            continue
        q = by_id.get(a.id)
        if q is None:
            log(f"  SKIPPED {a.id}: not in the eval set")
            continue
        try:
            j = judge_one(llm, q, a)
        except QuotaExhausted as e:
            failed += 1
            log(f"  STOPPED at {a.id}: {e}. Run the same command again after the reset.")
            break
        except LLMError as e:
            failed += 1
            log(f"  FAILED {a.id}: {e}")
            continue
        append_record(out, j)
        judged += 1
        log(f"  {a.id}: {j.verdict.value}")
    return judged, failed
