"""Measure the answer cache's similarity threshold (decision 0010).

The pairs in evals/cache/pairs.jsonl are new questions, none from the eval
set. Some should share an answer (paraphrases); the rest must not (a
negation, another organelle, another question about the same thing, another
language).

A threshold is safe when no must-not pair that passes the language check
reaches it. The chosen threshold is the lowest safe one plus a margin,
because 35 pairs are a small sample of what visitors will type.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pydantic import BaseModel, Field

from textbook_rag_agent.cache import language_of

PAIRS = Path("evals/cache/pairs.jsonl")
MARGIN = 0.01


class CachePair(BaseModel):
    kind: str = Field(min_length=1)
    match: bool
    a: str = Field(min_length=3)
    b: str = Field(min_length=3)


@dataclass(frozen=True)
class Scored:
    pair: CachePair
    similarity: float
    same_language: bool


@dataclass(frozen=True)
class Result:
    label: str
    scored: list[Scored]
    threshold: float  # lowest safe threshold plus the margin, rounded up to 0.005
    worst_blocked: float  # highest must-not similarity the language check lets through

    @property
    def recall(self) -> tuple[int, int]:
        matches = [s for s in self.scored if s.pair.match]
        return sum(s.similarity >= self.threshold for s in matches), len(matches)

    @property
    def false_hits(self) -> int:
        return sum(
            (not s.pair.match) and s.same_language and s.similarity >= self.threshold
            for s in self.scored
        )


def read_pairs(path: Path = PAIRS) -> list[CachePair]:
    pairs = [
        CachePair.model_validate_json(line)
        for line in path.read_text("utf-8").splitlines()
        if line.strip()
    ]
    for p in pairs:
        if p.match and language_of(p.a) != language_of(p.b):
            raise ValueError(f"a matching pair must share a language: {p.a!r} / {p.b!r}")
    return pairs


def score(
    pairs: Sequence[CachePair], embed: Callable[[str], Sequence[float]], label: str
) -> Result:
    def unit(text: str) -> np.ndarray:
        v = np.asarray(embed(text), dtype=np.float32)
        return v / np.linalg.norm(v)

    scored = [
        Scored(p, float(unit(p.a) @ unit(p.b)), language_of(p.a) == language_of(p.b)) for p in pairs
    ]
    blocked = [s.similarity for s in scored if not s.pair.match and s.same_language]
    worst = max(blocked, default=0.0)
    threshold = min(1.0, math.ceil((worst + MARGIN) * 200) / 200)
    return Result(label, scored, threshold, worst)


def to_markdown(results: Sequence[Result]) -> str:
    lines = [
        "# Answer cache threshold",
        "",
        "Pairs: evals/cache/pairs.jsonl (none from the eval set). A false hit is a "
        "must-not pair at or above the threshold that the language check lets through.",
        "",
        "| Prefix | Worst must-not similarity | Threshold | False hits | Paraphrases matched |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        hit, total = r.recall
        lines.append(
            f"| {r.label} | {r.worst_blocked:.3f} | {r.threshold:.3f} | {r.false_hits} "
            f"| {hit}/{total} |"
        )
    best = results[0]
    lines += [
        "",
        f"## Every pair ({best.label})",
        "",
        "| Similarity | Should match | Kind | Same language | A | B |",
        "|---|---|---|---|---|---|",
    ]
    for s in sorted(best.scored, key=lambda s: -s.similarity):
        lines.append(
            f"| {s.similarity:.3f} | {'yes' if s.pair.match else 'no'} | {s.pair.kind} "
            f"| {'yes' if s.same_language else 'no'} | {s.pair.a} | {s.pair.b} |"
        )
    return "\n".join(lines) + "\n"
