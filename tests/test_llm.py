import pytest
from fakes import FakeLLM
from google.genai import errors

from textbook_rag_agent import llm as llm_mod
from textbook_rag_agent.answer import run_answers
from textbook_rag_agent.evalset import EvalQuestion
from textbook_rag_agent.llm import (
    GeminiLLM,
    LLMError,
    QuotaExhausted,
    is_daily_quota,
    retry_delay_s,
)

# The real message from the free tier on 2026-12-11.
DAILY = (
    "You exceeded your current quota, please check your plan and billing details. "
    "* Quota exceeded for metric: generativelanguage.googleapis.com/"
    "generate_content_free_tier_requests, limit: 20, model: gemini-3.6-flash, description: "
    "Generate content requests per day limit exceeded on Free Tier. "
    "Please retry in 18h36m13.058031907s."
)
PER_MINUTE = "Quota exceeded for requests per minute. Please retry in 4.5s."


@pytest.mark.parametrize(
    ("msg", "seconds"),
    [
        (DAILY, 18 * 3600 + 36 * 60 + 13.058031907),
        (PER_MINUTE, 4.5),
        ("Please retry in 2m3s.", 123.0),
        ("no hint here", None),
    ],
)
def test_retry_delay(msg, seconds):
    assert retry_delay_s(msg) == pytest.approx(seconds) if seconds else retry_delay_s(msg) is None


def test_daily_quota_detection():
    assert is_daily_quota(DAILY)
    assert not is_daily_quota(PER_MINUTE)


class _Models:
    """Stands in for client.models: raises the scripted errors, then answers."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0

    def generate_content(self, **_):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _Usage:
    prompt_token_count = 3
    candidates_token_count = 4
    thoughts_token_count = None


class _Response:
    text = " hi "
    candidates = ()
    usage_metadata = _Usage()


def _gemini(script, monkeypatch):
    g = GeminiLLM(api_key="test-key", model="m", rate_limit_retries=2)
    models = _Models(script)
    monkeypatch.setattr(g, "_client", type("C", (), {"models": models})())
    sleeps = []
    monkeypatch.setattr(llm_mod.time, "sleep", sleeps.append)
    return g, models, sleeps


def _err(code, msg):
    return errors.APIError(code, {"error": {"message": msg, "code": code}})


def test_daily_quota_stops_at_once(monkeypatch):
    g, models, sleeps = _gemini([_err(429, DAILY)], monkeypatch)
    with pytest.raises(QuotaExhausted, match=r"resets in 18\.6 h"):
        g.generate(system="s", prompt="p")
    assert models.calls == 1
    assert sleeps == []


def test_per_minute_limit_waits_and_retries(monkeypatch):
    g, models, sleeps = _gemini([_err(429, PER_MINUTE), _Response()], monkeypatch)
    r = g.generate(system="s", prompt="p")
    assert (r.text, r.input_tokens, r.output_tokens, r.thinking_tokens) == ("hi", 3, 4, 0)
    assert models.calls == 2
    assert sleeps == [4.5]


def test_rate_limit_gives_up_after_retries(monkeypatch):
    g, models, _ = _gemini([_err(429, PER_MINUTE)] * 3, monkeypatch)
    with pytest.raises(LLMError, match="still rate-limited") as e:
        g.generate(system="s", prompt="p")
    assert not isinstance(e.value, QuotaExhausted)
    assert models.calls == 3


class TransportError(Exception):  # stands in for httpx/httpx2.TransportError
    pass


class RemoteProtocolError(TransportError):
    pass


def test_dropped_connection_is_retried(monkeypatch):
    g, models, sleeps = _gemini([RemoteProtocolError("disconnected"), _Response()], monkeypatch)
    assert g.generate(system="s", prompt="p").text == "hi"
    assert models.calls == 2
    assert sleeps == [2.0]


def test_dropped_connection_gives_up_after_retries(monkeypatch):
    g, models, _ = _gemini([RemoteProtocolError("disconnected")] * 3, monkeypatch)
    with pytest.raises(LLMError, match="RemoteProtocolError"):
        g.generate(system="s", prompt="p")
    assert models.calls == 3


def test_other_exceptions_are_not_retried(monkeypatch):
    g, models, _ = _gemini([ValueError("bug")], monkeypatch)
    with pytest.raises(LLMError, match="ValueError"):
        g.generate(system="s", prompt="p")
    assert models.calls == 1


def test_other_errors_are_not_retried_here(monkeypatch):
    g, models, _ = _gemini([_err(400, "bad request")], monkeypatch)
    with pytest.raises(LLMError, match="HTTP 400"):
        g.generate(system="s", prompt="p")
    assert models.calls == 1


def test_run_stops_on_exhausted_quota(tmp_path):
    qs = [
        EvalQuestion(
            id=i,
            language="en",
            type="factual",
            question=f"Question {i}?",
            reference_answer="r",
            sources=[{"book": "b", "chapter": "3", "page": 80}],
        )
        for i in "abc"
    ]
    llm = FakeLLM(lambda p: QuotaExhausted("quota") if "b" in p else "answer")
    logs = []
    assert run_answers(llm, qs, tmp_path / "a.jsonl", log=logs.append) == (1, 1)
    assert len(llm.calls) == 2  # "c" was never sent
    assert any("STOPPED at b" in m for m in logs)


# --- GeminiChat: history and call ids, against a fake client


class _FC:
    def __init__(self, name, args, id):
        self.name, self.args, self.id = name, args, id


class _ChatResponse:
    def __init__(self, calls):
        from google.genai import types

        self.function_calls = [_FC(*c) for c in calls]
        self.candidates = [type("Cand", (), {"content": types.Content(role="model", parts=[])})()]
        self.usage_metadata = _Usage()


class _RecordingModels(_Models):
    def __init__(self, script):
        super().__init__(script)
        self.contents = []

    def generate_content(self, **kw):
        self.contents.append(list(kw["contents"]))
        return super().generate_content(**kw)


def _chat(script, monkeypatch):
    from textbook_rag_agent.llm import ToolSpec

    g = GeminiLLM(api_key="test-key", model="m", rate_limit_retries=0)
    models = _RecordingModels(script)
    monkeypatch.setattr(g, "_client", type("C", (), {"models": models})())
    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: None)
    tool = ToolSpec(name="t", description="d", parameters={"type": "object", "properties": {}})
    return g.start_chat(system="s", tools=[tool]), models


def test_chat_returns_call_ids_and_sends_them_back(monkeypatch):
    chat, models = _chat(
        [_ChatResponse([("t", {"q": 1}, "call-7")]), _ChatResponse([])], monkeypatch
    )
    turn = chat.send(text="hi")
    assert turn.tool_calls[0].id == "call-7"
    chat.send(tool_results=[(turn.tool_calls[0], {"result": "ok"})])
    reply = models.contents[1][-1].parts[0].function_response
    assert (reply.name, reply.id, reply.response) == ("t", "call-7", {"result": "ok"})
    assert models.contents[1][-1].role == "user"


def test_failed_chat_request_leaves_history_unchanged(monkeypatch):
    chat, models = _chat([_err(400, "bad"), _ChatResponse([])], monkeypatch)
    with pytest.raises(LLMError):
        chat.send(text="first")
    chat.send(text="second")
    sent = models.contents[1]
    assert [c.parts[0].text for c in sent if c.role == "user"] == ["second"]
