"""Answer cache: reuse an earlier answer instead of calling the model again.

Two layers, tried in order:
1. Exact: the question, normalised (case, spaces, end punctuation), was
   asked before. Can't return a wrong answer.
2. Semantic: an earlier question's embedding is very close to this one's.
   The embedding model already runs locally for search, so this check costs
   no API calls. The danger is a false hit ("What do X do?" vs "What do X
   NOT do?"), so the threshold is measured, not guessed: decision 0010.

Safety rules:
- Entries only match within the same mode and the same language: Hindi in
  Devanagari, Hinglish, or English. Each needs an answer in its own language,
  even when the questions mean the same thing. Measured: an English and a
  Hinglish question can be 0.95 similar, so the threshold alone can't keep
  them apart.
- Every entry carries a version (answer model, prompts, index). Change any of
  them and old answers stop matching, so the cache never serves stale ones.
- A hit says which earlier question it matched, so a wrong match is visible.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import threading
import time
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np

# Chosen by measurement: docs/decisions/0010-answer-cache.md
DEFAULT_THRESHOLD = 0.95

Embed = Callable[[str], Sequence[float]]

_END_PUNCT = re.compile(r"[\s?.!।,;:]+$")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Same question, different typing: lowercase, single spaces, no end punctuation."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = _SPACES.sub(" ", text).strip()
    return _END_PUNCT.sub("", text)


# Common Hindi words written in Latin letters. One of them in a Latin-script
# question marks it as Hinglish. A heuristic, but it only has to tell English
# from Hinglish questions about a biology textbook. Words that are also
# English ("me", "to", "do") are left out on purpose: an English question
# tagged Hinglish could match a Hinglish answer.
_HINGLISH_WORDS = frozenset(
    {
        # question words
        "kya", "kyun", "kyon", "kaise", "kaun", "kahan", "kab", "kitna", "kitne", "kitni",
        # verbs
        "hai", "hain", "hota", "hoti", "hote", "karta", "karti", "karte", "kaam",
        "batao", "samjhao", "matlab",
        # small words
        "mein", "ka", "ki", "ke", "ko", "se", "aur", "nahi", "nahin",
        "wala", "wali", "yeh", "ye", "woh",
    }
)  # fmt: skip
_WORD = re.compile(r"[a-z]+")
_DEVANAGARI = re.compile(r"[\u0900-\u097f]")


def language_of(text: str) -> Literal["hi", "hi-Latn", "en"]:
    """Hindi (Devanagari), Hinglish (Hindi in Latin letters) or English."""
    if _DEVANAGARI.search(text):
        return "hi"
    words = set(_WORD.findall(text.casefold()))
    return "hi-Latn" if words & _HINGLISH_WORDS else "en"


def version_key(*parts: str) -> str:
    """A short hash of everything that changes an answer: model, prompts, index."""
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class CacheHit:
    kind: Literal["exact", "semantic"]
    matched_question: str
    similarity: float  # 1.0 for an exact hit
    payload: dict[str, Any]


@dataclass
class _Entry:
    mode: str
    lang: str
    question: str
    norm: str
    vector: np.ndarray | None
    payload: dict[str, Any]


class AnswerCache:
    """SQLite on disk, plus an in-memory copy of this version's entries for fast matching.

    `embed=None` turns the semantic layer off (exact matches only).
    """

    def __init__(
        self,
        path: Path,
        version: str,
        embed: Embed | None = None,
        threshold: float = DEFAULT_THRESHOLD,
    ) -> None:
        if not 0 < threshold <= 1:
            raise ValueError(f"threshold must be in (0, 1], got {threshold}")
        self.version = version
        self.threshold = threshold
        self._embed = embed
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            """CREATE TABLE IF NOT EXISTS answers (
                version TEXT NOT NULL, mode TEXT NOT NULL, lang TEXT NOT NULL,
                norm TEXT NOT NULL, question TEXT NOT NULL, vector TEXT,
                payload TEXT NOT NULL, created REAL NOT NULL,
                PRIMARY KEY (version, mode, norm))"""
        )
        self._db.commit()
        self._entries = [
            _Entry(mode, lang, question, norm, _vec(vector), json.loads(payload))
            for mode, lang, question, norm, vector, payload in self._db.execute(
                "SELECT mode, lang, question, norm, vector, payload FROM answers WHERE version = ?",
                (version,),
            )
        ]

    def __len__(self) -> int:
        return len(self._entries)

    def get(self, question: str, mode: str) -> CacheHit | None:
        norm, lang = normalize(question), language_of(question)
        with self._lock:
            same = [e for e in self._entries if e.mode == mode and e.lang == lang]
        for e in same:
            if e.norm == norm:
                return CacheHit("exact", e.question, 1.0, e.payload)
        if self._embed is None:
            return None
        candidates = [e for e in same if e.vector is not None]
        if not candidates:
            return None
        q = _unit(np.asarray(self._embed(question), dtype=np.float32))
        sims = np.stack([e.vector for e in candidates]) @ q
        best = int(np.argmax(sims))
        if sims[best] < self.threshold:
            return None
        e = candidates[best]
        return CacheHit("semantic", e.question, round(float(sims[best]), 4), e.payload)

    def put(self, question: str, mode: str, payload: dict[str, Any]) -> None:
        norm, lang = normalize(question), language_of(question)
        vector = _unit(np.asarray(self._embed(question), dtype=np.float32)) if self._embed else None
        entry = _Entry(mode, lang, question, norm, vector, payload)
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO answers VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    self.version,
                    mode,
                    lang,
                    norm,
                    question,
                    None if vector is None else json.dumps(vector.tolist()),
                    json.dumps(payload, ensure_ascii=False),
                    time.time(),
                ),
            )
            self._db.commit()
            self._entries = [
                e for e in self._entries if not (e.mode == mode and e.norm == norm)
            ] + [entry]

    def close(self) -> None:
        with self._lock:
            self._db.close()


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n else v


def _vec(raw: str | None) -> np.ndarray | None:
    return None if raw is None else np.asarray(json.loads(raw), dtype=np.float32)
