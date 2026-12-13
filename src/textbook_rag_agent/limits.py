"""Quota protection for the public demo.

The Gemini free tier allows about 20 requests a day per model. A public page
with no limits would break for everyone after a few curious visitors. So:

- DailyBudget: LLM calls the server may make today. Counted in real calls,
  because an agent answer can take several. The budget sits a little below
  the real quota so the last questions of the day don't fail halfway.
- VisitorLimit: questions one visitor may ask today, so one person (or bot)
  can't spend everyone's budget.

Cached answers cost nothing and count against neither.

The day resets at midnight Pacific time, when Gemini's free quota resets.
Counts live in memory: a restart resets them, but the real quota does not.
That's acceptable, because the server still turns Gemini's own quota error
into a friendly message, and it marks the budget as spent when that happens.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

_PACIFIC = ZoneInfo("America/Los_Angeles")


def pacific_day() -> str:
    return datetime.now(_PACIFIC).date().isoformat()


class DailyBudget:
    def __init__(self, limit: int, today: Callable[[], str] = pacific_day) -> None:
        if limit < 0:
            raise ValueError(f"limit must be >= 0, got {limit}")
        self.limit = limit
        self._today = today
        self._day = today()
        self._used = 0
        self._lock = threading.Lock()

    def _roll(self) -> None:
        day = self._today()
        if day != self._day:
            self._day, self._used = day, 0

    def remaining(self) -> int:
        with self._lock:
            self._roll()
            return max(0, self.limit - self._used)

    def spend(self, calls: int) -> None:
        with self._lock:
            self._roll()
            self._used += max(0, calls)

    def exhaust(self) -> None:
        """The real quota ran out before ours did: stop for the rest of the day."""
        with self._lock:
            self._roll()
            self._used = max(self._used, self.limit)


class VisitorLimit:
    def __init__(self, per_day: int, today: Callable[[], str] = pacific_day) -> None:
        if per_day < 0:
            raise ValueError(f"per_day must be >= 0, got {per_day}")
        self.per_day = per_day
        self._today = today
        self._day = today()
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def try_take(self, visitor: str) -> bool:
        """Count one question for this visitor; False if they've used today's share."""
        with self._lock:
            day = self._today()
            if day != self._day:  # a new day also clears yesterday's visitors
                self._day, self._counts = day, {}
            n = self._counts.get(visitor, 0)
            if n >= self.per_day:
                return False
            self._counts[visitor] = n + 1
            return True

    def give_back(self, visitor: str) -> None:
        """Undo a take when the question wasn't answered (model error, budget spent)."""
        with self._lock:
            n = self._counts.get(visitor, 0)
            if n > 0:
                self._counts[visitor] = n - 1
