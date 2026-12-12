"""The HTTP API, with a fake answerer: no API key, index or network needed."""

import pytest
from fastapi.testclient import TestClient

from textbook_rag_agent.answer import AnswerRecord, Mode, Step
from textbook_rag_agent.api import create_app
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
