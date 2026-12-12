import json

import pytest
from fakes import FakeLLM, fail

from textbook_rag_agent.answer import ANSWER_SYSTEM, AnswerRecord, MixedRunError, run_answers
from textbook_rag_agent.config import ConfigError, load_settings
from textbook_rag_agent.evalset import EvalQuestion, QuestionType
from textbook_rag_agent.judge import (
    Judgement,
    JudgeOutput,
    Verdict,
    apply_rules,
    run_judging,
    script_ok,
)
from textbook_rag_agent.report import summarize, to_markdown
from textbook_rag_agent.results import read_records

SRC = [{"book": "b", "chapter": "3", "page": 80}]
SRC2 = [*SRC, {"book": "b", "chapter": "3", "page": 83}]


def _q(id, type="factual", language="en", question="What is X?"):
    sources = {"unanswerable": [], "multi_hop": SRC2}.get(type, SRC)
    return EvalQuestion(
        id=id,
        language=language,
        type=type,
        question=question,
        reference_answer="ref",
        sources=sources,
    )


def _judge_json(match="correct", not_in_book=False):
    return json.dumps({"reason": "r", "says_not_in_book": not_in_book, "match": match})


# ------------------------------------------------------------------ rules


@pytest.mark.parametrize(
    ("type", "not_in_book", "match", "expected"),
    [
        # Unanswerable: only "the book doesn't say" is correct, whatever the facts.
        ("unanswerable", True, "correct", Verdict.CORRECT),
        ("unanswerable", True, "incorrect", Verdict.CORRECT),
        ("unanswerable", False, "correct", Verdict.INCORRECT),
        # Answerable: declining is wrong; otherwise the judge's match stands.
        ("factual", True, "correct", Verdict.INCORRECT),
        ("factual", False, "correct", Verdict.CORRECT),
        ("conceptual", False, "partially_correct", Verdict.PARTIAL),
        ("multi_hop", False, "incorrect", Verdict.INCORRECT),
    ],
)
def test_apply_rules(type, not_in_book, match, expected):
    o = JudgeOutput(reason="r", says_not_in_book=not_in_book, match=match)
    assert apply_rules(_q("q", type=type), o) is expected


@pytest.mark.parametrize(
    ("language", "text", "ok"),
    [
        ("hi", "राइबोसोम प्रोटीन संश्लेषण करते हैं।", True),
        # Hindi with English technical terms is still Hindi (vowel signs included).
        ("hi", "राइबोसोम protein synthesis करते हैं (CO2, ATP)।", True),
        ("hi", "माइटोकॉन्ड्रिया ATP बनाते हैं।", True),
        ("hi", "Ribosomes make proteins.", False),
        ("hi", "Ribosomes make proteins, यानी.", False),  # 1 of 4 words: too few
        ("hi-Latn", "Ribosome protein banata hai.", True),
        ("hi-Latn", "राइबोसोम प्रोटीन बनाता है।", False),
        ("en", "Ribosomes make proteins (12 ATP).", True),
        ("en", "123 + 456", False),  # no letters at all
    ],
)
def test_script_ok(language, text, ok):
    assert script_ok(language, text) is ok


# ---------------------------------------------------------------- answers


def test_answers_resume_and_survive_failures(tmp_path):
    out = tmp_path / "answers.jsonl"
    qs = [_q("a"), _q("b", question="Fail me"), _q("c")]
    llm = FakeLLM(lambda p: fail() if p == "Fail me" else f"answer to {p}")

    assert run_answers(llm, qs, out, log=lambda _: None) == (2, 1)
    assert [r.id for r in read_records(out, AnswerRecord)] == ["a", "c"]
    assert llm.calls[0]["system"] == ANSWER_SYSTEM
    assert llm.calls[0]["json_schema"] is None

    # Second run: only the failed question is asked again.
    llm2 = FakeLLM(lambda p: "now it works")
    assert run_answers(llm2, qs, out, log=lambda _: None) == (1, 0)
    assert [c["prompt"] for c in llm2.calls] == ["Fail me"]
    assert [r.id for r in read_records(out, AnswerRecord)] == ["a", "c", "b"]


# ---------------------------------------------------------------- judging


def _answers_file(tmp_path, *ids):
    out = tmp_path / "answers.jsonl"
    llm = FakeLLM(lambda p: "an answer")
    run_answers(llm, [_q(i) for i in ids], out, log=lambda _: None)
    return out


def _batch_reply(prompt, verdicts):
    """A judge reply for every id in the prompt, using verdicts[id] = (match, not_in_book)."""
    ids = [ln.removeprefix("### id: ") for ln in prompt.splitlines() if ln.startswith("### id: ")]
    items = [
        {"id": i, "reason": "r", "says_not_in_book": verdicts[i][1], "match": verdicts[i][0]}
        for i in ids
    ]
    return json.dumps({"items": items})


def test_judging_batches_applies_rules_and_resumes(tmp_path):
    answers = _answers_file(tmp_path, "a", "u", "x")
    qs = [_q("a"), _q("u", type="unanswerable"), _q("x")]
    out = tmp_path / "judged.jsonl"
    verdicts = {"a": ("correct", False), "u": ("correct", False), "x": ("incorrect", False)}
    llm = FakeLLM(lambda p: _batch_reply(p, verdicts))

    assert run_judging(llm, qs, answers, out, batch_size=2, log=lambda _: None) == (3, 0)
    assert len(llm.calls) == 2  # 3 answers in batches of 2
    js = {j.id: j for j in read_records(out, Judgement)}
    assert js["a"].verdict is Verdict.CORRECT
    assert js["u"].verdict is Verdict.INCORRECT  # answered a question the book doesn't cover
    assert js["x"].verdict is Verdict.INCORRECT
    assert js["a"].answer_tokens == 25  # output + thinking
    assert "Reference answer: ref" in llm.calls[0]["prompt"]

    llm2 = FakeLLM(lambda p: _batch_reply(p, verdicts))
    assert run_judging(llm2, qs, answers, out, log=lambda _: None) == (0, 0)
    assert llm2.calls == []  # everything already judged


@pytest.mark.parametrize(
    "bad_reply",
    [
        "not json",
        json.dumps({"items": []}),  # missing ids
        json.dumps(  # an id that wasn't sent
            {"items": [{"id": "zzz", "reason": "r", "says_not_in_book": False, "match": "correct"}]}
        ),
    ],
)
def test_bad_batch_reply_fails_the_batch_only(tmp_path, bad_reply):
    answers = _answers_file(tmp_path, "a", "b")
    out = tmp_path / "judged.jsonl"
    llm = FakeLLM(
        lambda p: bad_reply if "### id: a" in p else _batch_reply(p, {"b": ("correct", False)})
    )
    assert run_judging(llm, [_q("a"), _q("b")], answers, out, batch_size=1, log=lambda _: None) == (
        1,
        1,
    )
    assert [j.id for j in read_records(out, Judgement)] == ["b"]


def test_judging_skips_answers_not_in_eval_set(tmp_path):
    answers = _answers_file(tmp_path, "a", "gone")
    llm = FakeLLM(lambda p: _batch_reply(p, {"a": ("correct", False)}))
    logs = []
    assert run_judging(llm, [_q("a")], answers, tmp_path / "j.jsonl", log=logs.append) == (1, 0)
    assert any("SKIPPED gone" in m for m in logs)


def test_answers_refuse_to_mix_models(tmp_path):
    out = _answers_file(tmp_path, "a")
    other = FakeLLM(lambda p: "x", model="another-model")
    with pytest.raises(MixedRunError, match="fake-model"):
        run_answers(other, [_q("b")], out, log=lambda _: None)


# ----------------------------------------------------------------- report


def _j(id, verdict, type="factual", language="en", not_in_book=False, latency=1.0):
    return Judgement(
        id=id,
        language=language,
        type=type,
        judge_model="m",
        verdict=verdict,
        says_not_in_book=not_in_book,
        script_ok=True,
        reason="r",
        answer_latency_s=latency,
        answer_tokens=10,
    )


def test_summary_counts():
    js = [
        _j("a", Verdict.CORRECT, latency=1),
        _j("b", Verdict.PARTIAL, language="hi", latency=2),
        _j("c", Verdict.INCORRECT, not_in_book=True, latency=3),
        _j("u1", Verdict.CORRECT, type="unanswerable", not_in_book=True, latency=4),
        _j("u2", Verdict.INCORRECT, type="unanswerable", latency=100),
    ]
    s = summarize("t", js)
    assert s.overall.accuracy == pytest.approx((2 + 0.5) / 5)
    assert s.by_type["unanswerable"].correct == 1
    assert s.by_language["hi"].partial == 1
    assert s.declined_answerable == 1
    assert (s.admitted_unanswerable, s.n_unanswerable) == (1, 2)
    assert s.latency_p50_s == 3
    assert s.latency_p95_s == 100
    assert s.answer_tokens_total == 50
    md = to_markdown(s)
    assert "| **all** | 5 | 2 | 1 | 2 | **50%** | 5/5 |" in md
    assert "**1/2**" in md


# ----------------------------------------------------------------- config


def test_settings_need_a_key(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ConfigError, match="GEMINI_API_KEY is not set"):
        load_settings(env_file=None)


def test_settings_read_env_and_hide_the_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret-123")
    monkeypatch.setenv("ANSWER_MODEL", "m1")
    monkeypatch.setenv("MIN_INTERVAL_S", "4")
    s = load_settings(env_file=None)
    assert (s.answer_model, s.min_interval_s) == ("m1", 4.0)
    assert "secret-123" not in repr(s)


def test_settings_reject_bad_numbers(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("REQUEST_TIMEOUT_S", "soon")
    with pytest.raises(ConfigError, match="REQUEST_TIMEOUT_S"):
        load_settings(env_file=None)


def test_question_type_values_are_stable():
    # Saved result files use these strings; renaming one would break old runs.
    assert [t.value for t in QuestionType] == [
        "factual",
        "conceptual",
        "multi_hop",
        "unanswerable",
    ]
