"""A fake LLM for offline tests: returns scripted replies, records calls."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from textbook_rag_agent.llm import LLMError, LLMResult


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
