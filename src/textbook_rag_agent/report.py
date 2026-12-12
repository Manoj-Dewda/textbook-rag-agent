"""Turning judgements into a results table."""

from __future__ import annotations

import statistics
from collections.abc import Callable, Sequence

from pydantic import BaseModel

from textbook_rag_agent.answer import AnswerRecord, Mode
from textbook_rag_agent.evalset import QuestionType
from textbook_rag_agent.judge import Judgement, Verdict


class GroupStats(BaseModel):
    n: int
    correct: int
    partial: int
    incorrect: int
    script_ok: int

    @property
    def accuracy(self) -> float:
        """Correct = 1, partially correct = 0.5, incorrect = 0."""
        return (self.correct + 0.5 * self.partial) / self.n if self.n else 0.0


class Summary(BaseModel):
    run: str
    n: int
    overall: GroupStats
    by_type: dict[str, GroupStats]
    by_language: dict[str, GroupStats]
    # Of the answerable questions, how many did it wrongly decline?
    declined_answerable: int
    # Of the unanswerable ones, how many did it correctly say the book doesn't cover?
    admitted_unanswerable: int
    n_unanswerable: int
    latency_p50_s: float
    latency_p95_s: float
    answer_tokens_total: int
    citations: CitationStats | None = None


class CitationStats(BaseModel):
    n_answerable: int
    retrieved_ok: int  # needed pages were in the excerpts
    cited_ok: int  # cited the right pages
    n_unanswerable: int
    unanswerable_with_related_pages: int  # allowed (decision 0007); informational
    citations_in_excerpts: int  # of all questions
    n: int
    # Answerable questions not answered correctly, split by cause:
    missed_by_search: int  # the needed pages weren't in the excerpts
    missed_by_model: int  # they were, but the answer was still wrong


Summary.model_rebuild()


def _citation_stats(js: Sequence[Judgement]) -> CitationStats | None:
    rag = [j for j in js if j.citations_in_excerpts is not None]
    if not rag:
        return None
    ans = [j for j in rag if j.type is not QuestionType.UNANSWERABLE]
    unans = [j for j in rag if j.type is QuestionType.UNANSWERABLE]
    wrong = [j for j in ans if j.verdict is not Verdict.CORRECT]
    return CitationStats(
        n_answerable=len(ans),
        retrieved_ok=sum(bool(j.retrieved_ok) for j in ans),
        cited_ok=sum(bool(j.cited_ok) for j in ans),
        n_unanswerable=len(unans),
        unanswerable_with_related_pages=sum(j.has_citations for j in unans),
        citations_in_excerpts=sum(bool(j.citations_in_excerpts) for j in rag),
        n=len(rag),
        missed_by_search=sum(not j.retrieved_ok for j in wrong),
        missed_by_model=sum(bool(j.retrieved_ok) for j in wrong),
    )


def _stats(js: Sequence[Judgement]) -> GroupStats:
    return GroupStats(
        n=len(js),
        correct=sum(j.verdict is Verdict.CORRECT for j in js),
        partial=sum(j.verdict is Verdict.PARTIAL for j in js),
        incorrect=sum(j.verdict is Verdict.INCORRECT for j in js),
        script_ok=sum(j.script_ok for j in js),
    )


def _group(js: Sequence[Judgement], key: Callable[[Judgement], str]) -> dict[str, GroupStats]:
    keys = sorted({key(j) for j in js})
    return {k: _stats([j for j in js if key(j) == k]) for k in keys}


def _percentile(xs: Sequence[float], p: float) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, round(p * (len(xs) - 1)))], 2)


def summarize(run: str, js: Sequence[Judgement]) -> Summary:
    unans = [j for j in js if j.type is QuestionType.UNANSWERABLE]
    ans = [j for j in js if j.type is not QuestionType.UNANSWERABLE]
    lat = [j.answer_latency_s for j in js]
    return Summary(
        run=run,
        n=len(js),
        overall=_stats(js),
        by_type=_group(js, lambda j: j.type.value),
        by_language=_group(js, lambda j: j.language),
        declined_answerable=sum(j.says_not_in_book for j in ans),
        admitted_unanswerable=sum(j.says_not_in_book for j in unans),
        n_unanswerable=len(unans),
        latency_p50_s=round(statistics.median(lat), 2) if lat else 0.0,
        latency_p95_s=_percentile(lat, 0.95),
        answer_tokens_total=sum(j.answer_tokens for j in js),
        citations=_citation_stats(js),
    )


def _row(name: str, g: GroupStats) -> str:
    return (
        f"| {name} | {g.n} | {g.correct} | {g.partial} | {g.incorrect} "
        f"| **{g.accuracy:.0%}** | {g.script_ok}/{g.n} |"
    )


def to_markdown(s: Summary) -> str:
    head = (
        "| | n | correct | partial | incorrect | accuracy | right script |\n"
        "|---|---|---|---|---|---|---|"
    )
    lines = [
        f"# Results: `{s.run}`",
        "",
        f"{s.n} questions. Accuracy counts a partially correct answer as half.",
        "",
        head,
        _row("**all**", s.overall),
        *(_row(k, g) for k, g in s.by_type.items()),
        "",
        head,
        *(_row(k, g) for k, g in s.by_language.items()),
        "",
        f'- Said "the book doesn\'t cover this" on unanswerable questions: '
        f"**{s.admitted_unanswerable}/{s.n_unanswerable}**",
        f"- Wrongly declined answerable questions: "
        f"**{s.declined_answerable}/{s.n - s.n_unanswerable}**",
        f"- Answer latency: median {s.latency_p50_s}s, p95 {s.latency_p95_s}s",
        f"- Answer tokens (output + thinking), all questions: {s.answer_tokens_total:,}",
        *_citation_lines(s.citations),
        "",
        "With 40 questions, one question is 2.5 points: differences of a few "
        "points between runs are noise, not progress.",
    ]
    return "\n".join(lines) + "\n"


def _citation_lines(c: CitationStats | None) -> list[str]:
    if c is None:
        return []
    return [
        "",
        "## Retrieval and citations (checked in code)",
        "",
        f"- Needed pages were in the excerpts: **{c.retrieved_ok}/{c.n_answerable}**",
        f"- Cited the right pages: **{c.cited_ok}/{c.n_answerable}** (multi-hop: all needed pages)",
        f"- Unanswerable questions that pointed to related pages: "
        f"{c.unanswerable_with_related_pages}/{c.n_unanswerable} (allowed: decision 0007)",
        f"- Every cited page was one of the excerpts: **{c.citations_in_excerpts}/{c.n}**",
        f"- Answerable questions not fully correct: {c.missed_by_search + c.missed_by_model} "
        f"({c.missed_by_search} search missed the page, {c.missed_by_model} the model "
        "had the page but still missed)",
    ]


class AgentStats(BaseModel):
    n: int
    llm_calls_mean: float
    llm_calls_max: int
    searches_mean: float
    read_pages: int  # total read_page calls
    tool_errors: int
    forced_finishes: int  # hit the step limit
    multi_search: int  # questions with 2+ searches
    input_tokens_mean: float


def agent_stats(answers: Sequence[AnswerRecord]) -> AgentStats | None:
    ag = [a for a in answers if a.mode is Mode.AGENT]
    if not ag:
        return None
    # The prefetch search is automatic, not the model's choice: not counted.
    searches = [
        sum(s.tool == "search_textbook" and not s.args.get("prefetch") for s in a.steps) for a in ag
    ]
    return AgentStats(
        n=len(ag),
        llm_calls_mean=round(sum(a.llm_calls for a in ag) / len(ag), 2),
        llm_calls_max=max(a.llm_calls for a in ag),
        searches_mean=round(sum(searches) / len(ag), 2),
        read_pages=sum(s.tool == "read_page" for a in ag for s in a.steps),
        tool_errors=sum(not s.ok for a in ag for s in a.steps),
        forced_finishes=sum(bool(a.steps) and a.steps[-1].result == "(forced)" for a in ag),
        multi_search=sum(n >= 2 for n in searches),
        input_tokens_mean=round(sum(a.input_tokens for a in ag) / len(ag)),
    )


def agent_markdown(st: AgentStats | None) -> str:
    if st is None:
        return ""
    return "\n".join(
        [
            "",
            "## Agent behaviour",
            "",
            f"- LLM calls per question: mean {st.llm_calls_mean}, max {st.llm_calls_max}",
            f"- Extra searches the model chose, per question: mean {st.searches_mean}; "
            f"{st.multi_search}/{st.n} questions searched more than once",
            f"- read_page calls: {st.read_pages}",
            f"- Tool errors returned to the model: {st.tool_errors}",
            f"- Hit the step limit (forced answer): {st.forced_finishes}/{st.n}",
            f"- Input tokens per question: mean {st.input_tokens_mean:,.0f}",
            "",
        ]
    )
