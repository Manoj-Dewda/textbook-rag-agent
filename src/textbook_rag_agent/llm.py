"""The only module that talks to an LLM provider.

Everything else depends on the small `LLM` protocol below, not on Google's
SDK. That keeps tests offline (they pass a fake) and makes the provider
swappable in one place.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Protocol

from google import genai
from google.genai import errors, types


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str
    latency_s: float
    input_tokens: int
    output_tokens: int
    # "Thinking" models reason before answering; those tokens are billed as
    # output too, so they are tracked separately to explain cost and latency.
    thinking_tokens: int


class LLMError(RuntimeError):
    """The provider failed after its retries, or returned no usable text."""


class LLM(Protocol):
    model: str

    def generate(
        self, *, system: str, prompt: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResult: ...


class GeminiLLM:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_s: float = 60.0,
        min_interval_s: float = 0.0,
        attempts: int = 5,
    ) -> None:
        self.model = model
        self._min_interval_s = min_interval_s
        self._last_call = 0.0
        self._lock = threading.Lock()
        # The SDK retries rate limits (429), timeouts and server errors itself,
        # with exponential backoff. We configure it instead of writing our own.
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout_s * 1000),
                retry_options=types.HttpRetryOptions(
                    attempts=attempts, initial_delay=2.0, max_delay=60.0
                ),
            ),
        )

    def _pace(self) -> None:
        with self._lock:
            wait = self._last_call + self._min_interval_s - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()

    def generate(
        self, *, system: str, prompt: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResult:
        config = types.GenerateContentConfig(system_instruction=system)
        if json_schema is not None:
            # Structured output: the model must return JSON matching the schema.
            config.response_mime_type = "application/json"
            config.response_json_schema = json_schema

        self._pace()
        start = time.perf_counter()
        try:
            r = self._client.models.generate_content(
                model=self.model, contents=prompt, config=config
            )
        except errors.APIError as e:
            raise LLMError(f"{self.model}: HTTP {e.code}: {e.message}") from e
        except Exception as e:  # network errors that outlasted the retries
            raise LLMError(f"{self.model}: {type(e).__name__}: {e}") from e
        latency = time.perf_counter() - start

        text = r.text
        if not text or not text.strip():
            reason = r.candidates[0].finish_reason if r.candidates else "no candidates"
            raise LLMError(f"{self.model}: empty response (finish reason: {reason})")
        u = r.usage_metadata
        return LLMResult(
            text=text.strip(),
            model=self.model,
            latency_s=round(latency, 3),
            input_tokens=(u.prompt_token_count or 0) if u else 0,
            output_tokens=(u.candidates_token_count or 0) if u else 0,
            thinking_tokens=(u.thoughts_token_count or 0) if u else 0,
        )
