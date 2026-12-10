"""Sliding-window behaviour, including time and partial recovery."""

from __future__ import annotations

import math

import pytest

from ratelimiter import LimiterConfig, ManualClock, RateLimiter, Strategy


def make_limiter(limit: int = 3, window_seconds: float = 60.0):
    clock = ManualClock()
    config = LimiterConfig(
        strategy=Strategy.SLIDING_WINDOW,
        limit=limit,
        window_seconds=window_seconds,
    )
    return RateLimiter(config, clock=clock), clock


def test_accepts_up_to_the_limit_then_rejects():
    limiter, _ = make_limiter(limit=3)

    decisions = [limiter.check("client-a", "chat") for _ in range(3)]

    assert [d.allowed for d in decisions] == [True, True, True]
    assert [d.remaining for d in decisions] == [2, 1, 0]
    assert [d.retry_after for d in decisions] == [0.0, 0.0, 0.0]

    rejected = limiter.check("client-a", "chat")

    assert rejected.allowed is False
    assert rejected.remaining == 0
    assert rejected.retry_after == pytest.approx(60.0)


def test_capacity_comes_back_when_the_window_passes():
    limiter, clock = make_limiter(limit=2, window_seconds=10.0)
    assert limiter.allow("client-a", "chat")
    assert limiter.allow("client-a", "chat")
    assert not limiter.allow("client-a", "chat")

    clock.advance(9.0)
    assert not limiter.allow("client-a", "chat")

    clock.advance(1.0)
    assert limiter.allow("client-a", "chat")
    assert limiter.allow("client-a", "chat")
    assert not limiter.allow("client-a", "chat")


def test_recovery_time_counts_down_as_the_oldest_request_ages_out():
    limiter, clock = make_limiter(limit=1, window_seconds=10.0)
    assert limiter.allow("client-a", "chat")

    first = limiter.check("client-a", "chat")
    assert first.retry_after == pytest.approx(10.0)

    clock.advance(4.0)
    second = limiter.check("client-a", "chat")
    assert second.allowed is False
    assert second.retry_after == pytest.approx(6.0)

    clock.advance(6.0)
    assert limiter.allow("client-a", "chat")


def test_partial_recovery_with_a_costly_request():
    limiter, clock = make_limiter(limit=5, window_seconds=30.0)
    assert limiter.allow("client-a", "completions", cost=3)
    assert limiter.allow("client-a", "completions", cost=2)
    assert limiter.remaining("client-a", "completions") == 0

    rejected = limiter.check("client-a", "completions", cost=1)
    assert rejected.allowed is False
    # The two cost-2 requests age out 30s after they were made, the cost-3 one too.
    assert rejected.retry_after == pytest.approx(30.0)

    clock.advance(30.0)
    assert limiter.allow("client-a", "completions", cost=5)


def test_a_request_bigger_than_the_limit_can_never_fit():
    limiter, _ = make_limiter(limit=4)

    decision = limiter.check("client-a", "chat", cost=5)

    assert decision.allowed is False
    assert decision.retry_after == math.inf
    assert decision.remaining == 4


def test_remaining_does_not_consume_capacity():
    limiter, _ = make_limiter(limit=3)
    limiter.check("client-a", "chat")

    assert limiter.remaining("client-a", "chat") == 2
    assert limiter.remaining("client-a", "chat") == 2
    assert limiter.allow("client-a", "chat")
    assert limiter.allow("client-a", "chat")
    assert not limiter.allow("client-a", "chat")


def test_rejected_requests_do_not_take_a_slot():
    limiter, clock = make_limiter(limit=2, window_seconds=10.0)
    limiter.check("client-a", "chat")
    limiter.check("client-a", "chat")

    for _ in range(5):
        clock.advance(1.0)
        assert not limiter.allow("client-a", "chat")

    # The two accepted requests were made at t=0 and still expire at t=10.
    assert limiter.stats("client-a", "chat").accepted_requests == 2
    assert limiter.stats("client-a", "chat").rejected_requests == 5


def test_invalid_arguments_are_rejected():
    limiter, _ = make_limiter(limit=2)

    with pytest.raises(ValueError):
        limiter.check("client-a", "chat", cost=0)
    with pytest.raises(ValueError):
        limiter.check("", "chat")
    with pytest.raises(ValueError):
        limiter.check("client-a", "")
    with pytest.raises(ValueError):
        limiter.check("client-a", "chat", cost=1.5)
