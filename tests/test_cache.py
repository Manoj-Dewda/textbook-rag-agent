"""The answer cache, with a fake embedding: no model needed."""

import numpy as np
import pytest

from textbook_rag_agent.cache import AnswerCache, language_of, normalize, version_key

PAYLOAD = {"answer": "Vesicles carry materials.", "cited_pages": [80], "steps": []}

# Fake embedding: questions in the same group get the same direction, so
# their similarity is 1.0; different groups are orthogonal (0.0). "close"
# gives a vector at a known similarity to "vesicles".
_GROUPS = {"vesicle": 0, "पुटिका": 0, "centrosome": 1, "peroxisome": 2}


def fake_embed(text):
    v = np.zeros(4)
    if "close" in text:
        return [0.96, 0.28, 0.0, 0.0]  # cosine 0.96 with the vesicle group
    for word, i in _GROUPS.items():
        if word in text.lower():
            v[i] = 1.0
            return v.tolist()
    v[3] = 1.0
    return v.tolist()


@pytest.fixture
def cache(tmp_path):
    c = AnswerCache(tmp_path / "c.sqlite3", version="v1", embed=fake_embed, threshold=0.95)
    yield c
    c.close()


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("What do vesicles do?", "what do vesicles do"),
        ("What  do vesicles\tdo ?", "What do vesicles do?"),
        ("सेंट्रोसोम क्या करता है?", "सेंट्रोसोम क्या करता है।"),
    ],
)
def test_normalize_ignores_case_spaces_and_end_punctuation(a, b):
    assert normalize(a) == normalize(b)


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("What do vesicles do?", "en"),
        ("vesicles cell mein kya karte hain?", "hi-Latn"),
        ("centrosome ka function kya hai?", "hi-Latn"),
        ("सेंट्रोसोम क्या करता है?", "hi"),
        ("What is a kinase?", "en"),  # "kinase" contains "ki" but isn't the word "ki"
        ("Explain to me what vesicles do", "en"),  # "me" is English too
        ("vesicles ke baare me batao", "hi-Latn"),
    ],
)
def test_language_of(text, lang):
    assert language_of(text) == lang


def test_empty_cache_misses(cache):
    assert cache.get("What do vesicles do?", "rag") is None


def test_exact_hit_after_put(cache):
    cache.put("What do vesicles do?", "rag", PAYLOAD)
    hit = cache.get("what do vesicles do", "rag")
    assert hit is not None
    assert (hit.kind, hit.matched_question, hit.similarity) == (
        "exact",
        "What do vesicles do?",
        1.0,
    )
    assert hit.payload == PAYLOAD


def test_semantic_hit_above_threshold_and_miss_below(cache):
    cache.put("What do vesicles do?", "rag", PAYLOAD)
    hit = cache.get("What is the job of a vesicle in a cell?", "rag")
    assert hit is not None and hit.kind == "semantic"
    assert cache.get("What does the centrosome do?", "rag") is None


def test_threshold_is_inclusive_and_respected(tmp_path):
    strict = AnswerCache(tmp_path / "s.sqlite3", "v1", embed=fake_embed, threshold=0.97)
    strict.put("What do vesicles do?", "rag", PAYLOAD)
    assert strict.get("close question", "rag") is None  # 0.96 < 0.97
    loose = AnswerCache(tmp_path / "l.sqlite3", "v1", embed=fake_embed, threshold=0.96)
    loose.put("What do vesicles do?", "rag", PAYLOAD)
    hit = loose.get("close question", "rag")
    assert hit is not None and hit.similarity == pytest.approx(0.96, abs=1e-3)


def test_modes_never_share_answers(cache):
    cache.put("What do vesicles do?", "rag", PAYLOAD)
    assert cache.get("What do vesicles do?", "agent") is None


def test_languages_never_share_answers_even_when_meaning_matches(cache):
    # The fake embedding puts "vesicle" and "पुटिका" in one group (similarity 1.0),
    # the way a real multilingual model sees the same meaning across languages.
    cache.put("What do vesicles do?", "rag", PAYLOAD)
    assert cache.get("पुटिका क्या करती है?", "rag") is None
    assert cache.get("vesicles cell mein kya karte hain?", "rag") is None


def test_answers_survive_a_restart_within_the_same_version(tmp_path):
    path = tmp_path / "c.sqlite3"
    first = AnswerCache(path, "v1", embed=fake_embed)
    first.put("What do vesicles do?", "rag", PAYLOAD)
    first.close()
    again = AnswerCache(path, "v1", embed=fake_embed)
    assert len(again) == 1
    hit = again.get("What is the job of a vesicle?", "rag")
    assert hit is not None and hit.payload == PAYLOAD


def test_a_new_version_retires_old_answers(tmp_path):
    path = tmp_path / "c.sqlite3"
    old = AnswerCache(path, "v1", embed=fake_embed)
    old.put("What do vesicles do?", "rag", PAYLOAD)
    old.close()
    new = AnswerCache(path, "v2", embed=fake_embed)
    assert len(new) == 0
    assert new.get("What do vesicles do?", "rag") is None


def test_put_replaces_the_same_question(cache):
    cache.put("What do vesicles do?", "rag", PAYLOAD)
    cache.put("what do vesicles do", "rag", {**PAYLOAD, "answer": "newer"})
    assert len(cache) == 1
    assert cache.get("What do vesicles do?", "rag").payload["answer"] == "newer"


def test_without_embedding_only_exact_matches(tmp_path):
    c = AnswerCache(tmp_path / "c.sqlite3", "v1", embed=None)
    c.put("What do vesicles do?", "rag", PAYLOAD)
    assert c.get("What do vesicles do", "rag") is not None
    assert c.get("What is the job of a vesicle?", "rag") is None


@pytest.mark.parametrize("bad", [0, -0.1, 1.5])
def test_rejects_a_threshold_outside_0_to_1(tmp_path, bad):
    with pytest.raises(ValueError, match="threshold"):
        AnswerCache(tmp_path / "c.sqlite3", "v1", threshold=bad)


def test_version_key_changes_with_any_part():
    base = version_key("model", "prompt", "index")
    assert base == version_key("model", "prompt", "index")
    assert base != version_key("model", "prompt v2", "index")
    assert base != version_key("modelprompt", "index")  # parts don't run together
