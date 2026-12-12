import pytest

from textbook_rag_agent.book import Page, clean
from textbook_rag_agent.chunk import Chunk, ChunkConfig, chunk_pages
from textbook_rag_agent.evalset import EvalQuestion
from textbook_rag_agent.index import Hit, IndexConfig
from textbook_rag_agent.retrieval_eval import evaluate, satisfied_at, score

# ------------------------------------------------------------------ clean


def test_clean_removes_page_furniture_and_joins_lines():
    raw = "\n".join(
        [
            "The plasma membrane has membrane-",
            "bound proteins. It is semi-",
            "solid.",
            "58",
            "3 • Cell Structure and Function",
            "Access for free at openstax.org",
            "3.1 • How Cells Are Studied",
            "3 • Key Terms     85",
            "86     3 • Chapter Summary",
            "• Describe the roles of cells",  # a real bullet point: kept
        ]
    )
    assert clean(raw) == (
        "The plasma membrane has membrane-bound proteins. It is semi-solid. "
        "• Describe the roles of cells"
    )


# ---------------------------------------------------------------- chunking


def _pages(*sizes, chapter="3"):
    """Pages numbered from 10, with words w<page>_<i>."""
    return [
        Page("b", chapter, 10 + i, " ".join(f"w{10 + i}_{j}" for j in range(n)))
        for i, n in enumerate(sizes)
    ]


def test_chunks_have_size_and_overlap_and_cross_pages():
    chunks = chunk_pages(_pages(30, 30), ChunkConfig(size=20, overlap=5))
    words = [c.text.split() for c in chunks]
    assert all(len(w) == 20 for w in words[:-1])
    assert words[0][-5:] == words[1][:5]  # overlap
    assert chunks[1].pages == (10, 11)  # words 15-34 span both pages
    assert [c.id for c in chunks] == [f"b:3:{i}" for i in range(len(chunks))]
    # every word of the chapter is in some chunk
    all_words = {w for ws in words for w in ws}
    assert len(all_words) == 60


def test_chunks_do_not_cross_chapters():
    pages = [*_pages(25), Page("b", "5", 99, "x " * 25)]
    chunks = chunk_pages(pages, ChunkConfig(size=20, overlap=5))
    assert {c.chapter for c in chunks} == {"3", "5"}
    assert all(len(set(c.pages)) == 1 for c in chunks if c.chapter == "5")


def test_no_tiny_tail_chunk():
    # 35 words, size 20, overlap 5: chunks start at 0 and 15. A third chunk at
    # 30 would hold only 5 words already inside the second one.
    chunks = chunk_pages(_pages(35), ChunkConfig(size=20, overlap=5))
    assert len(chunks) == 2


def test_overlap_must_be_smaller_than_size():
    with pytest.raises(ValueError):
        chunk_pages(_pages(10), ChunkConfig(size=20, overlap=20))


def test_index_name_reflects_settings():
    a = IndexConfig().name()
    b = IndexConfig(chunking=ChunkConfig(size=300, overlap=50)).name()
    c = IndexConfig(use_prefixes=False).name()
    assert a == "embeddinggemma-300m__w200o50"
    assert c == "embeddinggemma-300m__w200o50__noprefix"
    assert len({a, b, c}) == 3


# ------------------------------------------------------------ hit scoring


def _hit(*pages):
    return Hit(Chunk(id="x", book="b", chapter="3", pages=pages, text="t"), 0.5)


def _eq(type, *pages, id="q"):
    return EvalQuestion(
        id=id,
        language="en",
        type=type,
        question=f"Question {id}?",
        reference_answer="A",
        sources=[{"book": "b", "chapter": "3", "page": p} for p in pages],
    )


def test_any_page_is_enough_for_factual():
    q = _eq("factual", 80, 95)
    assert satisfied_at(q, [_hit(70), _hit(94, 95), _hit(80)]) == 2
    assert satisfied_at(q, [_hit(70)]) is None


def test_multi_hop_needs_every_page():
    q = _eq("multi_hop", 80, 95)
    assert satisfied_at(q, [_hit(80), _hit(70), _hit(95)]) == 3
    assert satisfied_at(q, [_hit(79, 80), _hit(80)]) is None
    assert satisfied_at(q, [_hit(80, 81), _hit(95)]) == 2


def test_multi_hop_with_facts_needs_one_page_per_fact():
    q = EvalQuestion(
        id="q",
        language="en",
        type="multi_hop",
        question="Question?",
        reference_answer="A",
        sources=[{"book": "b", "chapter": "3", "page": p} for p in (80, 81, 95)],
        facts=[{"claim": "fact X", "pages": [80, 81]}, {"claim": "fact Y", "pages": [95]}],
    )
    assert satisfied_at(q, [_hit(81), _hit(70), _hit(95)]) == 3
    assert satisfied_at(q, [_hit(80), _hit(81)]) is None


def test_evaluate_skips_unanswerable_and_scores():
    qs = [
        _eq("factual", 80, id="a"),
        _eq("factual", 90, id="b"),
        EvalQuestion(
            id="u", language="en", type="unanswerable", question="Who?", reference_answer="-"
        ),
    ]
    hits = {"a": [_hit(80)], "b": [_hit(1), _hit(2), _hit(90)]}
    results = evaluate(lambda text, k: hits[text.split()[-1].rstrip("?")], qs)
    assert [(r.id, r.rank) for r in results] == [("a", 1), ("b", 3)]
    assert results[1].top_pages == [[1], [2], [90]]


def test_score():
    from textbook_rag_agent.retrieval_eval import QuestionResult

    rs = [
        QuestionResult(id=i, language="en", type="factual", rank=r, top_pages=[])
        for i, r in (("a", 1), ("b", 3), ("c", None), ("d", 7))
    ]
    s = score(rs)
    assert s.hit_at == {1: 0.25, 3: 0.5, 5: 0.5, 10: 0.75}
    assert s.mrr == round((1 + 1 / 3 + 1 / 7) / 4, 3)


def test_chunks_record_where_pages_change():
    pages = [
        Page(book="b", chapter="3", page=10, text="one two three"),
        Page(book="b", chapter="3", page=11, text="four five"),
    ]
    (c,) = chunk_pages(pages, ChunkConfig(size=20, overlap=5))
    assert c.pages == (10, 11)
    assert c.page_breaks == (3,)
    assert (
        c.text_with_page_markers(lambda p: f"p. {p}") == "[p. 10] one two three [p. 11] four five"
    )


def test_chunk_without_break_positions_gets_a_range_label():
    c = Chunk(id="b:3:0", book="b", chapter="3", pages=(10, 11), text="a b")
    assert c.text_with_page_markers(lambda p: f"p. {p}") == "[p. 10 to p. 11] a b"
