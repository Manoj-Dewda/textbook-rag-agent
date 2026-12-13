"""Settings, read from environment variables (and .env, if present).

Keys never appear in code or logs. A missing key fails at start-up with a
message that says how to fix it, not halfway through a run.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = ""
    answer_model: str = "gemini-3.5-flash-lite"
    judge_model: str = "gemini-3.5-flash"
    timeout_s: float = 60.0
    # Pause between requests, to stay under free-tier rate limits.
    min_interval_s: float = 0.0
    # Answers graded per judge request (the free tier limits requests per day).
    judge_batch_size: int = 10

    def __repr__(self) -> str:  # never print the key, even by accident
        return (
            f"Settings(answer_model={self.answer_model!r}, judge_model={self.judge_model!r}, "
            f"timeout_s={self.timeout_s}, min_interval_s={self.min_interval_s}, "
            f"gemini_api_key={'set' if self.gemini_api_key else 'missing'})"
        )


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from None


def load_settings(env_file: Path | None = Path(".env")) -> Settings:
    if env_file is not None and env_file.exists():
        # Real environment variables win over .env, so CI can override them.
        load_dotenv(env_file, override=False)
    s = Settings(
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        answer_model=os.environ.get("ANSWER_MODEL", "").strip() or Settings.answer_model,
        judge_model=os.environ.get("JUDGE_MODEL", "").strip() or Settings.judge_model,
        timeout_s=_float("REQUEST_TIMEOUT_S", Settings.timeout_s),
        min_interval_s=_float("MIN_INTERVAL_S", Settings.min_interval_s),
        judge_batch_size=int(_float("JUDGE_BATCH_SIZE", Settings.judge_batch_size)),
    )
    if not s.gemini_api_key:
        raise ConfigError(
            "GEMINI_API_KEY is not set. Copy .env.example to .env and add your key "
            "(free at https://aistudio.google.com)."
        )
    return s


@dataclass(frozen=True)
class ServeSettings:
    """Settings for the web server only. All optional: unset means no limit.

    The public demo sets the limits; someone running it locally with their
    own key usually doesn't need them.
    """

    daily_calls: int | None = None  # LLM calls the server may make per day
    questions_per_visitor: int | None = None  # live (uncached) questions per visitor per day
    cache_path: Path | None = Path("data/cache/answers.sqlite3")  # None: no cache
    cache_threshold: float | None = None  # None: the measured default
    trust_proxy: bool = False  # read the visitor's address from X-Forwarded-For


def _optional_int(name: str) -> int | None:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number, got {raw!r}") from None
    if value < 0:
        raise ConfigError(f"{name} must be 0 or more, got {value}")
    return value


def load_serve_settings(env_file: Path | None = Path(".env")) -> ServeSettings:
    if env_file is not None and env_file.exists():
        load_dotenv(env_file, override=False)
    cache = os.environ.get("CACHE_PATH", "").strip()
    threshold = os.environ.get("CACHE_THRESHOLD", "").strip()
    return ServeSettings(
        daily_calls=_optional_int("DEMO_DAILY_CALLS"),
        questions_per_visitor=_optional_int("DEMO_QUESTIONS_PER_VISITOR"),
        cache_path=(
            None if cache.lower() == "off" else Path(cache) if cache else ServeSettings.cache_path
        ),
        cache_threshold=_float("CACHE_THRESHOLD", 0.0) if threshold else None,
        trust_proxy=os.environ.get("TRUST_PROXY_HEADERS", "").strip().lower()
        in ("1", "true", "yes"),
    )
