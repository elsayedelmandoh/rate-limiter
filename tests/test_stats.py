"""Statistics: per key, filtered, aggregated, and reset."""

from __future__ import annotations

import pytest

from ratelimiter import LimiterConfig, ManualClock, RateLimiter, StatsSnapshot, Strategy


def make_limiter(limit: int = 2):
    clock = ManualClock()
    limiter = RateLimiter(
        LimiterConfig(strategy=Strategy.SLIDING_WINDOW, limit=limit, window_seconds=60.0),
        clock=clock,
    )
    return limiter, clock


def test_counters_track_requests_and_cost():
    limiter, _ = make_limiter(limit=3)
    limiter.check("client-a", "chat", cost=2)
    limiter.check("client-a", "chat", cost=1)
    limiter.check("client-a", "chat", cost=1)

    stats = limiter.stats("client-a", "chat")

    assert stats.accepted_requests == 2
    assert stats.rejected_requests == 1
    assert stats.accepted_cost == 3
    assert stats.rejected_cost == 1
    assert stats.total_requests == 3
    assert stats.rejection_rate == pytest.approx(1 / 3)


def test_filters_by_client_and_by_resource():
    limiter, _ = make_limiter(limit=1)
    limiter.check("client-a", "chat")
    limiter.check("client-a", "chat")
    limiter.check("client-a", "embeddings")
    limiter.check("client-b", "chat")

    assert limiter.stats("client-a").accepted_requests == 2
    assert limiter.stats(resource="chat").accepted_requests == 2
    assert limiter.stats().accepted_requests == 3
    assert limiter.stats("nobody").total_requests == 0


def test_empty_snapshot_has_no_rejection_rate():
    snapshot = StatsSnapshot()
    assert snapshot.total_requests == 0
    assert snapshot.rejection_rate == 0.0
    assert snapshot.as_dict()["rejection_rate"] == 0.0


def test_reset_clears_state_and_counters():
    limiter, _ = make_limiter(limit=1)
    limiter.check("client-a", "chat")
    limiter.check("client-a", "chat")

    removed = limiter.reset("client-a", "chat")

    assert removed == 1
    assert limiter.stats("client-a", "chat").total_requests == 0
    assert limiter.keys() == []
    assert limiter.allow("client-a", "chat")


def test_reset_without_filters_clears_everything():
    limiter, _ = make_limiter(limit=1)
    limiter.check("client-a", "chat")
    limiter.check("client-b", "chat")

    assert limiter.reset() == 2
    assert limiter.keys() == []
