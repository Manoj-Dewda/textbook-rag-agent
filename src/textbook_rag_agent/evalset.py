"""The evaluation set: questions with known answers, written by hand.

Every later phase is scored against this file, so it is validated strictly.
A mistake here (a duplicate id, an answerable question with no source)
would silently corrupt every number we report.
"""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class QuestionType(StrEnum):
    # The answer is stated in one place in the text.
    FACTUAL = "factual"
    # The answer needs an explanation built from the text ("why", "how").
    CONCEPTUAL = "conceptual"
    # The answer needs facts from two or more places in the text.
    MULTI_HOP = "multi_hop"
    # The text does not contain the answer. The right reply is to say so.
    # These catch a system that makes things up instead of admitting it.
    UNANSWERABLE = "unanswerable"


class SourceRef(BaseModel):
    """Where in the textbook the answer is."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    book: str = Field(min_length=1)
    chapter: str = Field(min_length=1)
    page: int = Field(ge=1)


class EvalQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    # A BCP 47 language tag: a language code, optionally with a script.
    # "en", "hi" (Hindi in Devanagari), "hi-Latn" (Hindi typed in English
    # letters, often called Hinglish).
    language: str = Field(pattern=r"^[a-z]{2,3}(-[A-Z][a-z]{3})?$")
    type: QuestionType
    question: str = Field(min_length=3)
    reference_answer: str = Field(min_length=1)
    # The pages that hold the answer; retrieval is scored on finding them.
    # For factual and conceptual questions, finding ANY listed page is enough
    # (some answers appear on more than one page). For multi_hop questions,
    # ALL listed pages are needed.
    sources: tuple[SourceRef, ...] = ()

    @model_validator(mode="after")
    def _sources_match_type(self) -> EvalQuestion:
        if self.type is QuestionType.UNANSWERABLE and self.sources:
            raise ValueError("an unanswerable question cannot have sources")
        if self.type is not QuestionType.UNANSWERABLE and not self.sources:
            raise ValueError(f"a {self.type.value} question needs at least one source")
        if self.type is QuestionType.MULTI_HOP and len(set(self.sources)) < 2:
            raise ValueError("a multi_hop question needs two or more different sources")
        return self


class EvalSetError(ValueError):
    """The eval file is malformed. The message names the line."""


def load_eval_set(path: Path) -> list[EvalQuestion]:
    """Read a JSONL file: one question per line. Blank lines are allowed.

    Fails on the first bad line, naming it, instead of skipping it: a
    skipped question would quietly change what the scores mean.
    """
    questions: list[EvalQuestion] = []
    seen: dict[str, int] = {}
    with path.open(encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                q = EvalQuestion.model_validate(json.loads(line))
            except (json.JSONDecodeError, ValidationError) as e:
                raise EvalSetError(f"{path}:{line_no}: {e}") from e
            if q.id in seen:
                raise EvalSetError(
                    f"{path}:{line_no}: duplicate id {q.id!r} (first used on line {seen[q.id]})"
                )
            seen[q.id] = line_no
            questions.append(q)
    if not questions:
        raise EvalSetError(f"{path}: no questions")
    return questions
