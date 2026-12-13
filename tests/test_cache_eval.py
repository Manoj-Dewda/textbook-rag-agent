"""Threshold measurement for the answer cache, with a fake embedding."""

import json

import numpy as np
import pytest

from textbook_rag_agent.cache_eval import CachePair, read_pairs, score

VECTORS = {
    # similarity with "A": B 0.99 (paraphrase), C 0.93 (must not match),
    # H 0.98 but Hinglish, so the language check blocks it.
    "What do vesicles do?": [1.0, 0.0],
    "What is the job of vesicles?": [0.99, 0.1411],
    "What do vacuoles do?": [0.93, 0.3676],
    "vesicles kya karte hain?": [0.98, 0.199],
}


def fake_embed(text):
    return VECTORS[text]


def pair(b, match, kind="k"):
    return CachePair(kind=kind, match=match, a="What do vesicles do?", b=b)


def test_threshold_is_worst_must_not_plus_margin_rounded_up():
    r = score(
        [
            pair("What is the job of vesicles?", True),
            pair("What do vacuoles do?", False),
            pair("vesicles kya karte hain?", False),  # blocked by language, ignored
        ],
        fake_embed,
        "fake",
    )
    assert r.worst_blocked == pytest.approx(0.93, abs=1e-3)
    assert r.threshold == pytest.approx(0.94)
    assert r.false_hits == 0
    assert r.recall == (1, 1)


def test_real_pair_file_is_valid_and_has_both_kinds():
    pairs = read_pairs()
    assert any(p.match for p in pairs) and any(not p.match for p in pairs)
    kinds = {p.kind for p in pairs if not p.match}
    assert {"negation", "other_topic", "other_question", "other_language"} <= kinds


def test_real_pairs_share_no_question_with_the_eval_set():
    with open("evals/questions.jsonl", encoding="utf-8") as f:
        eval_questions = {json.loads(line)["question"] for line in f if line.strip()}
    for p in read_pairs():
        assert p.a not in eval_questions and p.b not in eval_questions


def test_a_matching_pair_across_languages_is_rejected(tmp_path):
    path = tmp_path / "pairs.jsonl"
    bad = pair("vesicles kya karte hain?", True)
    path.write_text(bad.model_dump_json() + "\n", "utf-8")
    with pytest.raises(ValueError, match="share a language"):
        read_pairs(path)


def test_fake_vectors_are_unit_length():  # guards the numbers in the test above
    for v in VECTORS.values():
        assert np.linalg.norm(v) == pytest.approx(1.0, abs=1e-3)
