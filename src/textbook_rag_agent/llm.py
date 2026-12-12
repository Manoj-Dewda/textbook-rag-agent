"""The only module that talks to an LLM provider.

Everything else depends on the small `LLM` protocol below, not on Google's
SDK. That keeps tests offline (they pass a fake) and makes the provider
swappable in one place.
"""

from __future__ import annotations

import re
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


class QuotaExhausted(LLMError):
    """A daily (or other long) quota is used up. Retrying soon is pointless:
    callers stop the whole run and resume it after the reset."""


# Retry waits longer than this are treated as "quota exhausted", not "slow down".
MAX_RATE_LIMIT_WAIT_S = 120.0
# Status codes the SDK may retry by itself. 429 is left out on purpose: we
# handle it below, because a per-minute limit (wait and retry) and a per-day
# limit (stop) both come back as 429 and need opposite responses.
_SDK_RETRY_CODES = [408, 500, 502, 503, 504, 529]


def retry_delay_s(message: str) -> float | None:
    """Parse "Please retry in 18h36m13.05s" / "retry in 4.2s" from a 429 message."""
    m = re.search(r"retry in ((?:\d+h)?(?:\d+m)?[\d.]+s)", message)
    if not m:
        return None
    parts = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?([\d.]+)s", m.group(1))
    if not parts:
        return None
    h, mins, secs = parts.groups()
    return int(h or 0) * 3600 + int(mins or 0) * 60 + float(secs)


def is_daily_quota(message: str) -> bool:
    return bool(re.search(r"per ?day|PerDay", message, re.IGNORECASE))


class LLM(Protocol):
    model: str

    def generate(
        self, *, system: str, prompt: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResult: ...


NETWORK_RETRIES = 2


def is_dropped_connection(e: BaseException) -> bool:
    """True for connection-level failures (server hung up, reset, refused).

    The SDK retries HTTP error codes but not these. It can run on httpx or
    httpx2, so match the shared base class by name instead of importing one.
    """
    return any(c.__name__ == "TransportError" for c in type(e).__mro__)


class GeminiLLM:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_s: float = 60.0,
        min_interval_s: float = 0.0,
        attempts: int = 5,
        rate_limit_retries: int = 3,
    ) -> None:
        self.model = model
        self._min_interval_s = min_interval_s
        self._last_call = 0.0
        self._lock = threading.Lock()
        self._rate_limit_retries = rate_limit_retries
        # The SDK retries server errors itself, with exponential backoff. We
        # configure it instead of writing our own. Rate limits (429) and dropped
        # connections are handled in generate().
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=int(timeout_s * 1000),
                retry_options=types.HttpRetryOptions(
                    attempts=attempts,
                    initial_delay=2.0,
                    max_delay=60.0,
                    http_status_codes=_SDK_RETRY_CODES,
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

        network_failures = 0
        attempt = 0
        while True:
            self._pace()
            start = time.perf_counter()
            try:
                r = self._client.models.generate_content(
                    model=self.model, contents=prompt, config=config
                )
                break
            except errors.APIError as e:
                msg = str(e.message or "")
                if e.code != 429:
                    raise LLMError(f"{self.model}: HTTP {e.code}: {msg}") from e
                delay = retry_delay_s(msg)
                if is_daily_quota(msg) or (delay or 0) > MAX_RATE_LIMIT_WAIT_S:
                    wait = f" (resets in {delay / 3600:.1f} h)" if delay else ""
                    raise QuotaExhausted(f"{self.model}: daily quota used up{wait}") from e
                if attempt == self._rate_limit_retries:
                    raise LLMError(f"{self.model}: still rate-limited after retries") from e
                time.sleep(delay if delay is not None else 2.0 * 2**attempt)
                attempt += 1
            except Exception as e:
                if is_dropped_connection(e) and network_failures < NETWORK_RETRIES:
                    network_failures += 1
                    time.sleep(2.0 * network_failures)
                    continue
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
