import json

import pytest
from fakes import FakeLLM

from textbook_rag_agent.answer import (
    ANSWER_SYSTEM,
    AnswerRecord,
    Mode,
    RagOutput,
    RetrievedChunk,
    answer_rag,
    format_excerpts,
)
from textbook_rag_agent.book import Book, Chapter
from textbook_rag_agent.chunk import Chunk
from textbook_rag_agent.evalset import EvalQuestion
from textbook_rag_agent.index import Hit
from textbook_rag_agent.judge import Judgement, JudgeOutput, Verdict, check_citations
from textbook_rag_agent.llm import LLMError
from textbook_rag_agent.report import summarize, to_markdown

BOOK = Book(
    id="b",
    title="B",
    pdf=None,  # type: ignore[arg-type]
    sha256="",
    page_offset=14,
    chapters=(Chapter("3", "Cells", 71, 98),),
)


def _hit(*pages, text="chunk text", score=0.8, breaks=()):
    chunk = Chunk(
        id=f"b:3:{pages[0]}", book="b", chapter="3", pages=pages, text=text, page_breaks=breaks
    )
    return Hit(chunk, score)


def _q(type="factual", sources=(84,), id="q1"):
    return EvalQuestion(
        id=id,
        language="en",
        type=type,
        question="What is in a plant cell wall?",
        reference_answer="cellulose",
        sources=[{"book": "b", "chapter": "3", "page": p} for p in sources],
    )


def _mq():
    return EvalQuestion(
        id="q1",
        language="en",
        type="multi_hop",
        question="How do X and Y relate?",
        reference_answer="ref",
        sources=[{"book": "b", "chapter": "3", "page": p} for p in (84, 85, 90)],
        facts=[{"claim": "fact X", "pages": [84, 85]}, {"claim": "fact Y", "pages": [90]}],
    )


# --------------------------------------------------------------- prompting


def test_excerpts_are_labelled_with_printed_pages():
    hits = [
        _hit(84, text="Cellulose is here."),
        _hit(85, 86, text="Vacuole ends. Wall", breaks=(2,)),
    ]
    text = format_excerpts(hits, BOOK)
    assert text == (
        "Excerpt 1: [p. 70] Cellulose is here.\n\nExcerpt 2: [p. 71] Vacuole ends. [p. 72] Wall"
    )


def test_answer_rag_sends_excerpts_and_stores_pdf_pages():
    hits = [_hit(84), _hit(90, 91)]
    reply = json.dumps({"answer": " Cellulose. ", "cited_pages": [70, 70]})
    llm = FakeLLM(lambda p: reply)
    rec = answer_rag(llm, _q(), lambda text, k: hits[:k], BOOK, k=2)

    call = llm.calls[0]
    assert call["system"] == ANSWER_SYSTEM  # same system prompt as the baseline
    assert call["json_schema"] == RagOutput.model_json_schema()
    assert "[p. 70] chunk text" in call["prompt"]
    assert call["prompt"].rstrip().endswith("Question: What is in a plant cell wall?")
    assert rec.mode is Mode.RAG
    assert rec.answer == "Cellulose."
    assert rec.cited_pages == [84]  # printed 70 -> PDF 84, duplicates removed
    assert [c.pages for c in rec.retrieved] == [[84], [90, 91]]


def test_answer_rag_rejects_invalid_json():
    llm = FakeLLM(lambda p: "Cellulose (p. 70)")
    with pytest.raises(LLMError, match="not valid JSON"):
        answer_rag(llm, _q(), lambda text, k: [_hit(84)], BOOK)


# --------------------------------------------------------------- citations


def _rec(cited, retrieved=((84,), (90,))):
    return AnswerRecord(
        id="q1",
        mode=Mode.RAG,
        model="m",
        question="?",
        answer="a",
        latency_s=1,
        input_tokens=1,
        output_tokens=1,
        thinking_tokens=0,
        retrieved=[RetrievedChunk(chunk_id="c", pages=list(p), score=0.5) for p in retrieved],
        cited_pages=list(cited),
    )


@pytest.mark.parametrize(
    ("q", "rec", "expected"),
    [
        # factual: right page retrieved and cited
        (_q(), _rec([84]), (True, True, True)),
        # factual: right page retrieved, but cited the wrong one
        (_q(), _rec([90]), (True, False, True)),
        # factual: cited a page it was never given (invented citation)
        (_q(), _rec([84, 99]), (True, True, False)),
        # factual: search missed the page entirely
        (_q(sources=(77,)), _rec([84]), (False, False, True)),
        # multi-hop: needs all pages retrieved and cited
        (_q("multi_hop", (84, 90)), _rec([84, 90]), (True, True, True)),
        (_q("multi_hop", (84, 90)), _rec([84]), (True, False, True)),
        (_q("multi_hop", (84, 95)), _rec([84]), (False, False, True)),
        # multi-hop with facts: one page per fact is enough. Fact 1 is on
        # 84 or 85, fact 2 only on 90.
        (_mq(), _rec([85, 90], ((85,), (90,))), (True, True, True)),
        (_mq(), _rec([84, 90], ((84, 85), (90,))), (True, True, True)),
        (_mq(), _rec([84, 85], ((84, 85), (90,))), (True, False, True)),
        (_mq(), _rec([85], ((85,),)), (False, False, True)),
        # unanswerable: no "right page" exists; citing a related page it saw
        # is allowed (decision 0007), citing one it never saw is not
        (_q("unanswerable", ()), _rec([]), (None, None, True)),
        (_q("unanswerable", ()), _rec([84]), (None, None, True)),
        (_q("unanswerable", ()), _rec([99]), (None, None, False)),
    ],
)
def test_check_citations(q, rec, expected):
    c = check_citations(q, rec)
    assert (c.retrieved_ok, c.cited_ok, c.citations_in_excerpts) == expected


def test_closed_book_answers_have_no_citation_checks():
    rec = _rec([84]).model_copy(update={"mode": Mode.CLOSED_BOOK})
    c = check_citations(_q(), rec)
    assert (c.retrieved_ok, c.cited_ok, c.citations_in_excerpts) == (None, None, None)


# ------------------------------------------------------------------ report


def _j(id, verdict, type="factual", retrieved_ok=True, cited_ok=True, in_excerpts=True):
    return Judgement(
        id=id,
        language="en",
        type=type,
        judge_model="m",
        verdict=verdict,
        says_not_in_book=type == "unanswerable",
        script_ok=True,
        reason="r",
        answer_latency_s=1,
        answer_tokens=1,
        retrieved_ok=None if type == "unanswerable" else retrieved_ok,
        cited_ok=None if type == "unanswerable" else cited_ok,
        citations_in_excerpts=in_excerpts,
        has_citations=type == "unanswerable",
    )


def test_report_splits_failures_by_cause():
    js = [
        _j("a", Verdict.CORRECT),
        _j("b", Verdict.INCORRECT, retrieved_ok=False, cited_ok=False),  # search missed
        _j("c", Verdict.PARTIAL, cited_ok=False, in_excerpts=False),  # model missed
        _j("u", Verdict.CORRECT, type="unanswerable"),
    ]
    c = summarize("rag", js).citations
    assert c is not None
    assert (c.retrieved_ok, c.cited_ok, c.n_answerable) == (2, 1, 3)
    assert (c.unanswerable_with_related_pages, c.n_unanswerable) == (1, 1)
    assert (c.citations_in_excerpts, c.n) == (3, 4)
    assert (c.missed_by_search, c.missed_by_model) == (1, 1)
    md = to_markdown(summarize("rag", js))
    assert "Cited the right pages: **1/3**" in md
    assert "1 search missed the page, 1 the model had the page but still missed" in md


def test_closed_book_report_has_no_citation_section():
    j = _j("a", Verdict.CORRECT).model_copy(
        update={"retrieved_ok": None, "cited_ok": None, "citations_in_excerpts": None}
    )
    s = summarize("baseline", [j])
    assert s.citations is None
    assert "citations" not in to_markdown(s).lower()


def test_judge_output_schema_unchanged():
    # Saved judgements rely on these field names.
    assert set(JudgeOutput.model_fields) == {"reason", "says_not_in_book", "match"}


def test_recheck_citations_updates_saved_judgements_without_changing_verdicts():
    from textbook_rag_agent.judge import recheck_citations

    q = _q("unanswerable", ())
    old = _j("q1", Verdict.CORRECT, type="unanswerable").model_copy(
        update={"cited_ok": False, "has_citations": False}  # stored under the old rule
    )
    (new,) = recheck_citations([q], [_rec([84])], [old])
    assert (new.cited_ok, new.citations_in_excerpts, new.has_citations) == (None, True, True)
    assert new.verdict is Verdict.CORRECT and new.reason == old.reason


def test_recheck_citations_keeps_judgements_whose_answer_is_missing():
    from textbook_rag_agent.judge import recheck_citations

    j = _j("gone", Verdict.CORRECT)
    assert recheck_citations([], [], [j]) == [j]
