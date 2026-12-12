"""A fake LLM for offline tests: returns scripted replies, records calls."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from textbook_rag_agent.llm import ChatTurn, LLMError, LLMResult, ToolCall


class FakeLLM:
    def __init__(self, reply: Callable[[str], str | Exception], model: str = "fake-model"):
        self.model = model
        self._reply = reply
        self.calls: list[dict[str, Any]] = []

    def generate(
        self, *, system: str, prompt: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResult:
        self.calls.append({"system": system, "prompt": prompt, "json_schema": json_schema})
        out = self._reply(prompt)
        if isinstance(out, Exception):
            raise out
        return LLMResult(
            text=out,
            model=self.model,
            latency_s=1.5,
            input_tokens=10,
            output_tokens=20,
            thinking_tokens=5,
        )


def fail(msg: str = "boom") -> LLMError:
    return LLMError(msg)


class FakeChat:
    """Plays the model's side of a tool-calling conversation from a script:
    each item is the list of (tool name, args) for one model turn."""

    def __init__(self, script: list[list[tuple[str, dict[str, Any]]]]):
        self._script = list(script)
        self.sent: list[dict[str, Any]] = []

    def send(self, *, text=None, tool_results=(), only_tool=None) -> ChatTurn:
        self.sent.append({"text": text, "tool_results": list(tool_results), "only_tool": only_tool})
        calls = tuple(ToolCall(name=n, args=a) for n, a in self._script.pop(0))
        return ChatTurn(
            tool_calls=calls,
            text="",
            latency_s=0.5,
            input_tokens=100,
            output_tokens=10,
            thinking_tokens=0,
        )


class FakeChatLLM(FakeLLM):
    def __init__(self, script, model: str = "fake-model"):
        super().__init__(lambda p: "", model)
        self.chat = FakeChat(script)
        self.system: str | None = None
        self.tools: list[Any] = []

    def start_chat(self, *, system, tools):
        self.system, self.tools = system, list(tools)
        return self.chat
