"""Scoring search on its own, before any LLM is involved.

For each answerable question we search, then check the results against the
pages the eval set says hold the answer:

- hit@k: are the needed pages among the top k results? For factual and
  conceptual questions any listed page is enough; for multi-hop questions
  every listed page must be covered (see evalset.py).
- MRR (mean reciprocal rank): 1/rank of the result where the question is first
  satisfied, averaged. 1.0 means always at rank 1; 0.5 means rank 2 on
  average. It rewards putting the right chunk first, not just somewhere.

Unanswerable questions are skipped here: there is no right page to find.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pydantic import BaseModel

from textbook_rag_agent.evalset import EvalQuestion, QuestionType
from textbook_rag_agent.index import Hit

KS = (1, 3, 5, 10)


def satisfied_at(q: EvalQuestion, hits: Sequence[Hit]) -> int | None:
    """1-based rank at which the results first contain what `q` needs, or None."""
    needed = {s.page for s in q.sources}
    found: set[int] = set()
    for rank, h in enumerate(hits, start=1):
        found |= needed & set(h.chunk.pages)
        if q.type is QuestionType.MULTI_HOP:
            if found == needed:
                return rank
        elif found:
            return rank
    return None


class QuestionResult(BaseModel):
    id: str
    language: str
    type: QuestionType
    rank: int | None  # None: not satisfied within the results
    top_pages: list[list[int]]  # pages of each returned chunk, for debugging


class Scores(BaseModel):
    n: int
    hit_at: dict[int, float]
    mrr: float


def score(results: Sequence[QuestionResult]) -> Scores:
    n = len(results)
    if n == 0:
        return Scores(n=0, hit_at={k: 0.0 for k in KS}, mrr=0.0)
    hit_at = {k: sum(r.rank is not None and r.rank <= k for r in results) / n for k in KS}
    mrr = sum(1 / r.rank for r in results if r.rank is not None) / n
    return Scores(n=n, hit_at=hit_at, mrr=round(mrr, 3))


def evaluate(
    search: Callable[[str, int], list[Hit]], questions: Sequence[EvalQuestion]
) -> list[QuestionResult]:
    out = []
    for q in questions:
        if q.type is QuestionType.UNANSWERABLE:
            continue
        hits = search(q.question, max(KS))
        out.append(
            QuestionResult(
                id=q.id,
                language=q.language,
                type=q.type,
                rank=satisfied_at(q, hits),
                top_pages=[list(h.chunk.pages) for h in hits],
            )
        )
    return out


def report(name: str, results: Sequence[QuestionResult]) -> str:
    head = "| | n | " + " | ".join(f"hit@{k}" for k in KS) + " | MRR |"
    sep = "|---|---|" + "---|" * len(KS) + "---|"

    def row(label: str, rs: Sequence[QuestionResult]) -> str:
        s = score(rs)
        return (
            f"| {label} | {s.n} | "
            + " | ".join(f"{s.hit_at[k]:.0%}" for k in KS)
            + f" | {s.mrr:.2f} |"
        )

    types = sorted({r.type.value for r in results})
    langs = sorted({r.language for r in results})
    misses = [r for r in results if r.rank is None or r.rank > 5]
    lines = [
        f"# Retrieval: `{name}`",
        "",
        head,
        sep,
        row("**all**", results),
        *(row(t, [r for r in results if r.type.value == t]) for t in types),
        "",
        head,
        sep,
        *(row(lang, [r for r in results if r.language == lang]) for lang in langs),
        "",
        f"## Not found in the top 5 ({len(misses)})",
        "",
        *(f"- `{r.id}`: rank {r.rank or '>10'}" for r in misses),
    ]
    return "\n".join(lines) + "\n"
