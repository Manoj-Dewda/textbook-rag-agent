"""The HTTP API, with a fake answerer: no API key, index or network needed."""

import pytest
from fastapi.testclient import TestClient

from textbook_rag_agent.answer import AnswerRecord, Mode, Step
from textbook_rag_agent.api import Guards, create_app
from textbook_rag_agent.cache import AnswerCache
from textbook_rag_agent.limits import DailyBudget, VisitorLimit
from textbook_rag_agent.llm import LLMError, QuotaExhausted


def _record(question, mode, cited=(95, 94, 94), steps=()):
    return AnswerRecord(
        id="live-1",
        mode=Mode.AGENT if mode == "agent" else Mode.RAG,
        model="fake",
        question=question,
        answer=f"answer to: {question}",
        latency_s=1.234,
        input_tokens=10,
        output_tokens=5,
        thinking_tokens=0,
        cited_pages=list(cited),
        steps=list(steps),
        llm_calls=len(steps) or 1,
    )


@pytest.fixture
def calls():
    return []


@pytest.fixture
def client(calls):
    def answer(question, mode):
        calls.append((question, mode))
        steps = [
            Step(tool="search_textbook", args={"query": "x"}, ok=True, result="..."),
            Step(tool="final_answer", args={"answer": "a"}, ok=True, result="..."),
        ]
        return _record(question, mode, steps=steps if mode == "agent" else ())

    with TestClient(create_app(answerer=answer)) as c:
        yield c


def _failing_client(error):
    def answer(question, mode):
        raise error

    return TestClient(create_app(answerer=answer))


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_ask_defaults_to_rag_and_returns_printed_pages(client, calls):
    r = client.post("/ask", json={"question": "What is a ribosome?"})
    assert r.status_code == 200
    body = r.json()
    assert calls == [("What is a ribosome?", "rag")]
    assert body["answer"] == "answer to: What is a ribosome?"
    # PDF pages 94, 95 (duplicates removed) are printed pages 80, 81
    assert body["cited_pages"] == [80, 81]
    assert body["mode"] == "rag"
    assert body["latency_s"] == 1.23
    assert body["steps"] == []


def test_agent_mode_returns_its_tool_calls(client, calls):
    body = client.post("/ask", json={"question": "Why?", "mode": "agent"}).json()
    assert calls == [("Why?", "agent")]
    assert body["steps"] == [{"tool": "search_textbook", "args": {"query": "x"}, "ok": True}]
    assert body["llm_calls"] == 2


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": "hi"},  # too short
        {"question": "x" * 501},  # too long
        {"question": "What is a cell?", "mode": "closed-book"},  # not offered
    ],
)
def test_rejects_bad_requests_before_calling_the_model(client, calls, payload):
    assert client.post("/ask", json=payload).status_code == 422
    assert calls == []


@pytest.mark.parametrize(
    ("error", "status"),
    [(QuotaExhausted("quota details"), 503), (LLMError("internal details"), 502)],
)
def test_model_errors_become_clean_http_errors(error, status):
    with _failing_client(error) as c:
        r = c.post("/ask", json={"question": "What is a cell?"})
    assert r.status_code == status
    assert "details" not in r.text  # internal error text is not shown to users


def test_serves_the_web_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "/ask" in r.text


# --- answer cache and quota protection ---


def _guarded(tmp_path, calls, *, daily=None, per_visitor=None, trust_proxy=False, cache=True):
    def answer(question, mode):
        calls.append((question, mode))
        return _record(question, mode)

    guards = Guards(
        budget=None if daily is None else DailyBudget(daily),
        visitors=None if per_visitor is None else VisitorLimit(per_visitor),
        trust_proxy=trust_proxy,
    )
    c = AnswerCache(tmp_path / "cache.sqlite3", "v1") if cache else None
    return TestClient(create_app(answerer=answer, cache=c, guards=guards))


def test_a_repeated_question_comes_from_the_cache_without_a_model_call(tmp_path, calls):
    with _guarded(tmp_path, calls) as c:
        first = c.post("/ask", json={"question": "What do vesicles do?"}).json()
        again = c.post("/ask", json={"question": "what do vesicles do"}).json()
    assert len(calls) == 1
    assert first["cached"] is None and first["llm_calls"] == 1
    assert again["answer"] == first["answer"]
    assert again["cited_pages"] == first["cited_pages"]
    assert again["llm_calls"] == 0
    assert again["cached"] == {
        "kind": "exact",
        "matched_question": "What do vesicles do?",
        "similarity": 1.0,
    }


def test_cached_answers_skip_both_limits(tmp_path, calls):
    with _guarded(tmp_path, calls, daily=1, per_visitor=1) as c:
        assert c.post("/ask", json={"question": "What do vesicles do?"}).status_code == 200
        for _ in range(3):
            r = c.post("/ask", json={"question": "What do vesicles do?"})
            assert r.status_code == 200 and r.json()["cached"] is not None
    assert len(calls) == 1


def test_visitor_limit_refuses_before_calling_the_model(tmp_path, calls):
    with _guarded(tmp_path, calls, per_visitor=2) as c:
        assert c.post("/ask", json={"question": "Question one?"}).status_code == 200
        assert c.post("/ask", json={"question": "Question two?"}).status_code == 200
        r = c.post("/ask", json={"question": "Question three?"})
    assert r.status_code == 429
    assert "live questions" in r.json()["detail"]
    assert len(calls) == 2


def test_daily_budget_counts_llm_calls_and_then_refuses(tmp_path, calls):
    with _guarded(tmp_path, calls, daily=3) as c:
        # each fake answer takes one LLM call
        c.post("/ask", json={"question": "Question one?"})
        assert c.get("/status").json()["live_calls_left_today"] == 2
        c.post("/ask", json={"question": "Question two?"})
        c.post("/ask", json={"question": "Question three?"})
        r = c.post("/ask", json={"question": "Question four?"})
    assert r.status_code == 503
    assert "quota" in r.json()["detail"]
    assert len(calls) == 3


def test_a_refused_question_does_not_use_up_the_visitors_share(tmp_path, calls):
    with _guarded(tmp_path, calls, daily=0, per_visitor=1) as c:
        assert c.post("/ask", json={"question": "Question one?"}).status_code == 503
        assert c.post("/ask", json={"question": "Question one?"}).status_code == 503  # not 429


def test_real_quota_error_marks_the_budget_spent_and_is_not_cached(tmp_path):
    def answer(question, mode):
        raise QuotaExhausted("details")

    budget = DailyBudget(15)
    cache = AnswerCache(tmp_path / "c.sqlite3", "v1")
    app = create_app(answerer=answer, cache=cache, guards=Guards(budget=budget))
    with TestClient(app) as c:
        assert c.post("/ask", json={"question": "Question one?"}).status_code == 503
        assert c.get("/status").json() == {"live_calls_left_today": 0, "cached_answers": 0}


def test_proxy_header_is_used_only_when_trusted(tmp_path, calls):
    ip = {"X-Forwarded-For": "9.9.9.9, 10.0.0.1"}
    with _guarded(tmp_path, calls, per_visitor=1, trust_proxy=True) as c:
        assert c.post("/ask", json={"question": "Question one?"}, headers=ip).status_code == 200
        # same proxy, different visitor: allowed
        other = {"X-Forwarded-For": "8.8.8.8"}
        assert c.post("/ask", json={"question": "Question two?"}, headers=other).status_code == 200
        assert c.post("/ask", json={"question": "Question three?"}, headers=ip).status_code == 429
    with _guarded(tmp_path / "x", calls, per_visitor=1) as c:
        # not trusted: the header is ignored, so both count as the same visitor
        assert c.post("/ask", json={"question": "Q one?"}, headers=ip).status_code == 200
        r = c.post("/ask", json={"question": "Q two?"}, headers={"X-Forwarded-For": "8.8.8.8"})
        assert r.status_code == 429


def test_status_without_limits_or_cache(client):
    assert client.get("/status").json() == {"live_calls_left_today": None, "cached_answers": 0}
