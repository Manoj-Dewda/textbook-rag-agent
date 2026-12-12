from textbook_rag_agent.chunk import Chunk
from textbook_rag_agent.index import Hit
from textbook_rag_agent.keyword import BM25, hybrid, rrf, tokenize


def _c(id, text):
    return Chunk(id=id, book="b", chapter="3", pages=(1,), text=text)


CHUNKS = [
    _c("a", "The fluid mosaic model was proposed by Singer and Nicolson in 1972."),
    _c("b", "Cells are the basic unit of life. The cell membrane surrounds the cell."),
    _c("c", "Photosynthesis uses light energy, water and carbon dioxide."),
    _c("d", "The cell wall of a plant cell is made of cellulose."),
]


def test_tokenize_keeps_hindi_words_whole_and_drops_stopwords():
    assert tokenize("What is the Fluid-Mosaic model?") == ["fluid-mosaic", "model"]
    assert tokenize("प्रकाश संश्लेषण क्या है?") == ["प्रकाश", "संश्लेषण", "क्या", "है"]
    assert tokenize("Golgi apparatus ka kaam kya hai?") == ["golgi", "apparatus", "kaam"]
    # Word-final vowel signs survive; only punctuation is stripped.
    assert tokenize("(माइटोकॉन्ड्रिया), ATP।") == ["माइटोकॉन्ड्रिया", "atp"]


def test_bm25_ranks_the_chunk_with_rare_query_words_first():
    bm = BM25(CHUNKS)
    assert bm.search("who proposed the fluid mosaic model", 2)[0].chunk.id == "a"
    assert bm.search("cellulose", 4)[0].chunk.id == "d"


def test_bm25_rare_words_outweigh_common_ones():
    bm = BM25(CHUNKS)
    s = bm.scores("cell cellulose")
    # "cell" appears in two chunks, "cellulose" in one: chunk d wins.
    assert max(range(4), key=lambda i: s[i]) == 3


def test_bm25_returns_nothing_for_no_matching_words():
    assert BM25(CHUNKS).search("zebra", 3) == []


def _hits(*ids):
    by_id = {c.id: c for c in CHUNKS}
    return [Hit(by_id[i], 1.0) for i in ids]


def test_rrf_rewards_agreement():
    fused = rrf([_hits("a", "b", "c"), _hits("c", "a", "d")], k=4)
    # a: 1/61 + 1/62, c: 1/63 + 1/61, b: 1/62, d: 1/63
    assert [h.chunk.id for h in fused] == ["a", "c", "b", "d"]


def test_hybrid_fuses_both_searches():
    bm = BM25(CHUNKS)
    dense_calls = []

    def dense(q, k):
        dense_calls.append(k)
        return _hits("b", "c")

    search = hybrid(dense, bm, candidates=10)
    ids = [h.chunk.id for h in search("fluid mosaic model of the cell membrane", 3)]
    assert dense_calls == [10]
    assert ids[0] in {"a", "b"}  # each is top of one list
    assert set(ids) >= {"a", "b"}
