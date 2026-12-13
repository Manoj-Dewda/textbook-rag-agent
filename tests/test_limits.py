"""Quota protection: the daily budget and the per-visitor limit."""

import pytest

from textbook_rag_agent.limits import DailyBudget, VisitorLimit


class Clock:
    def __init__(self):
        self.day = "2026-12-13"

    def __call__(self):
        return self.day


def test_budget_counts_llm_calls_down_to_zero():
    b = DailyBudget(5, today=Clock())
    assert b.remaining() == 5
    b.spend(2)  # an agent answer that took two calls
    assert b.remaining() == 3
    b.spend(4)  # overshoot is possible (agent answers vary); never negative
    assert b.remaining() == 0


def test_budget_resets_on_a_new_day():
    clock = Clock()
    b = DailyBudget(5, today=clock)
    b.spend(5)
    clock.day = "2026-12-14"
    assert b.remaining() == 5


def test_exhaust_stops_the_rest_of_the_day_only():
    clock = Clock()
    b = DailyBudget(15, today=clock)
    b.spend(3)
    b.exhaust()  # Gemini said the real quota is gone
    assert b.remaining() == 0
    clock.day = "2026-12-14"
    assert b.remaining() == 15


def test_visitor_gets_their_share_then_is_refused():
    v = VisitorLimit(2, today=Clock())
    assert v.try_take("1.2.3.4") and v.try_take("1.2.3.4")
    assert not v.try_take("1.2.3.4")
    assert v.try_take("5.6.7.8")  # other visitors are unaffected


def test_give_back_restores_one_question():
    v = VisitorLimit(1, today=Clock())
    assert v.try_take("a")
    v.give_back("a")
    assert v.try_take("a")
    v.give_back("nobody")  # never below zero, never an error


def test_visitor_counts_reset_on_a_new_day():
    clock = Clock()
    v = VisitorLimit(1, today=clock)
    assert v.try_take("a")
    clock.day = "2026-12-14"
    assert v.try_take("a")


@pytest.mark.parametrize("cls", [DailyBudget, VisitorLimit])
def test_rejects_negative_limits(cls):
    with pytest.raises(ValueError):
        cls(-1)
