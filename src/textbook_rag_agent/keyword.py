"""Keyword search (BM25) and hybrid search (keywords + embeddings).

BM25 scores a chunk by the question's words it contains: rare words count
more (idf), repeating a word helps less each time (k1), and long chunks don't
win just by being long (b). It is written out here, about 40 lines, instead
of imported, because it is worth understanding.

Hybrid search runs BM25 and embedding search, then merges the two ranked lists
with Reciprocal Rank Fusion (RRF): each chunk scores sum(1 / (K + rank)) over
the lists it appears in. RRF uses only ranks, so it doesn't matter that BM25
scores and cosine similarities are on different scales.
"""

from __future__ import annotations

import math
import unicodedata
from collections import Counter
from collections.abc import Callable, Sequence

from textbook_rag_agent.chunk import Chunk
from textbook_rag_agent.index import Hit

# Very common English words carry no information about which chunk is right.
_STOP_WORDS = """
a an and are as at be by can do does for from has have how i in into is it its
of on or that the their there these this to was what when where which who why
will with you your ke ka ki kya hai hain mein se aur
"""
_STOP = set(_STOP_WORDS.split())


def tokenize(text: str) -> list[str]:
    """Lowercase, split on whitespace, strip punctuation from word edges.

    Splitting on whitespace (not a \\w+ regex) keeps Hindi words whole:
    Devanagari vowel signs are not \\w characters, so a regex would cut
    "प्रकाश" into pieces, and "क्या?" must lose only its "?".
    """
    words = (_strip_punct(w) for w in text.lower().split())
    return [w for w in words if w and w not in _STOP]


def _is_punct(c: str) -> bool:
    # Unicode categories P* (punctuation) and S* (symbols). Not "anything that
    # isn't \w": Devanagari vowel signs aren't \w, and would be stripped too.
    return unicodedata.category(c)[0] in "PS"


def _strip_punct(word: str) -> str:
    start, end = 0, len(word)
    while start < end and _is_punct(word[start]):
        start += 1
    while end > start and _is_punct(word[end - 1]):
        end -= 1
    return word[start:end]


class BM25:
    def __init__(self, chunks: Sequence[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = list(chunks)
        self.k1, self.b = k1, b
        self._tf = [Counter(tokenize(c.text)) for c in self.chunks]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = sum(self._len) / len(self._len) if self._len else 0.0
        df = Counter(w for tf in self._tf for w in tf)
        n = len(self.chunks)
        self._idf = {w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()}

    def scores(self, query: str) -> list[float]:
        terms = tokenize(query)
        out = []
        for tf, length in zip(self._tf, self._len, strict=True):
            s = 0.0
            for t in terms:
                f = tf.get(t, 0)
                if f:
                    norm = f + self.k1 * (1 - self.b + self.b * length / self._avg)
                    s += self._idf[t] * f * (self.k1 + 1) / norm
            out.append(s)
        return out

    def search(self, query: str, k: int) -> list[Hit]:
        ranked = sorted(enumerate(self.scores(query)), key=lambda x: -x[1])
        return [Hit(self.chunks[i], s) for i, s in ranked[:k] if s > 0]


RRF_K = 60  # the standard constant; dampens the gap between rank 1 and rank 2


def rrf(lists: Sequence[Sequence[Hit]], k: int) -> list[Hit]:
    scores: dict[str, float] = {}
    chunks: dict[str, Chunk] = {}
    for hits in lists:
        for rank, h in enumerate(hits, start=1):
            scores[h.chunk.id] = scores.get(h.chunk.id, 0.0) + 1 / (RRF_K + rank)
            chunks[h.chunk.id] = h.chunk
    best = sorted(scores, key=lambda cid: -scores[cid])[:k]
    return [Hit(chunks[cid], round(scores[cid], 5)) for cid in best]


def hybrid(
    dense: Callable[[str, int], list[Hit]], bm25: BM25, candidates: int = 20
) -> Callable[[str, int], list[Hit]]:
    """A search function that fuses `candidates` results from each method."""

    def search(query: str, k: int) -> list[Hit]:
        return rrf([dense(query, candidates), bm25.search(query, candidates)], k)

    return search
