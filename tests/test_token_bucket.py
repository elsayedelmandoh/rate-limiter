"""Token-bucket behaviour: bursts, continuous refill, and recovery time."""

from __future__ import annotations

import math

import pytest

from ratelimiter import LimiterConfig, ManualClock, RateLimiter, Strategy


def make_limiter(capacity: int = 3, window_seconds: float = 3.0, refill_rate=None):
    clock = ManualClock()
    config = LimiterConfig(
        strategy=Strategy.TOKEN_BUCKET,
        limit=capacity,
        window_seconds=window_seconds,
        refill_rate=refill_rate,
    )
    return RateLimiter(config, clock=clock), clock


def test_bucket_starts_full_and_allows_a_burst():
    limiter, _ = make_limiter(capacity=3)

    decisions = [limiter.check("client-a", "chat") for _ in range(3)]

    assert [d.allowed for d in decisions] == [True, True, True]
    assert [d.remaining for d in decisions] == [2, 1, 0]

    rejected = limiter.check("client-a", "chat")

    assert rejected.allowed is False
    assert rejected.remaining == 0
    # One token per second at the default refill rate of limit / window.
    assert rejected.retry_after == pytest.approx(1.0)


def test_tokens_refill_continuously():
    limiter, clock = make_limiter(capacity=2, window_seconds=4.0)  # 0.5 tokens/s
    assert limiter.allow("client-a", "chat")
    assert limiter.allow("client-a", "chat")
    assert not limiter.allow("client-a", "chat")

    clock.advance(1.0)
    assert not limiter.allow("client-a", "chat")

    clock.advance(1.0)
    assert limiter.allow("client-a", "chat")
    assert not limiter.allow("client-a", "chat")


def test_partial_refill_is_reported_as_a_fraction_of_the_recovery_time():
    limiter, clock = make_limiter(capacity=4, refill_rate=0.5)
    assert limiter.allow("client-a", "chat", cost=4)

    clock.advance(3.0)  # 1.5 tokens back
    rejected = limiter.check("client-a", "chat", cost=2)

    assert rejected.allowed is False
    assert rejected.remaining == 1
    assert rejected.retry_after == pytest.approx(1.0)  # needs 0.5 more tokens at 0.5/s

    clock.advance(1.0)
    assert limiter.allow("client-a", "chat", cost=2)


def test_bucket_never_fills_past_capacity():
    limiter, clock = make_limiter(capacity=2)
    assert limiter.allow("client-a", "chat", cost=2)

    clock.advance(3600.0)

    assert limiter.remaining("client-a", "chat") == 2
    assert limiter.allow("client-a", "chat", cost=2)
    assert not limiter.allow("client-a", "chat")


def test_a_cost_bigger_than_the_bucket_can_never_fit():
    limiter, _ = make_limiter(capacity=3)

    decision = limiter.check("client-a", "chat", cost=4)

    assert decision.allowed is False
    assert decision.retry_after == math.inf
    assert decision.remaining == 3


def test_custom_refill_rate_overrides_the_window():
    limiter, clock = make_limiter(capacity=10, window_seconds=3600.0, refill_rate=2.0)
    assert limiter.allow("client-a", "chat", cost=10)

    clock.advance(0.5)
    assert limiter.remaining("client-a", "chat") == 1
    assert limiter.allow("client-a", "chat")
    assert not limiter.allow("client-a", "chat")


def test_fractional_refill_accumulates_across_checks():
    limiter, clock = make_limiter(capacity=1, refill_rate=0.25)
    assert limiter.allow("client-a", "chat")

    for _ in range(3):
        clock.advance(1.0)
        assert not limiter.allow("client-a", "chat")

    clock.advance(1.0)
    assert limiter.allow("client-a", "chat")
