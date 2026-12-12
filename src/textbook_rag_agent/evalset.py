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


class Fact(BaseModel):
    """One fact a multi-hop answer needs, and every page that states it.

    Textbooks repeat themselves: "ribosomes make proteins" is on several
    pages. Listing them all means an answer that cites any one of them is
    counted as supported, instead of being marked wrong for not citing the
    one page the question's author happened to think of.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    claim: str = Field(min_length=3)
    pages: tuple[int, ...] = Field(min_length=1)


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
    # ALL listed pages are needed, unless `facts` says which pages are
    # interchangeable.
    sources: tuple[SourceRef, ...] = ()
    # multi_hop only: the facts the answer combines. Each fact is satisfied
    # by any one of its pages; every fact must be satisfied.
    facts: tuple[Fact, ...] = ()

    def page_groups(self) -> list[frozenset[int]]:
        """What retrieval and citations must cover: one page from every group.

        factual/conceptual: one group (any source page will do).
        multi_hop: one group per fact, or one per source page if no facts.
        unanswerable: no groups (nothing to find).
        """
        if self.type is QuestionType.UNANSWERABLE:
            return []
        if self.type is QuestionType.MULTI_HOP:
            if self.facts:
                return [frozenset(f.pages) for f in self.facts]
            return [frozenset({s.page}) for s in dict.fromkeys(self.sources)]
        return [frozenset(s.page for s in self.sources)]

    @model_validator(mode="after")
    def _sources_match_type(self) -> EvalQuestion:
        if self.type is QuestionType.UNANSWERABLE and self.sources:
            raise ValueError("an unanswerable question cannot have sources")
        if self.type is not QuestionType.UNANSWERABLE and not self.sources:
            raise ValueError(f"a {self.type.value} question needs at least one source")
        if self.type is QuestionType.MULTI_HOP and len(set(self.sources)) < 2:
            raise ValueError("a multi_hop question needs two or more different sources")
        if self.facts:
            if self.type is not QuestionType.MULTI_HOP:
                raise ValueError("only a multi_hop question can list facts")
            if len(self.facts) < 2:
                raise ValueError("a multi_hop question needs two or more facts")
            fact_pages = {p for f in self.facts for p in f.pages}
            source_pages = {s.page for s in self.sources}
            if fact_pages != source_pages:
                raise ValueError(
                    f"fact pages {sorted(fact_pages)} must match"
                    f" source pages {sorted(source_pages)}"
                )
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
