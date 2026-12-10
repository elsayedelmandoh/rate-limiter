"""Clients and resources must not share a budget."""

from __future__ import annotations

import pytest

from ratelimiter import LimiterConfig, ManualClock, RateLimiter, Strategy


def make_limiter(strategy: Strategy, limit: int = 2):
    clock = ManualClock()
    config = LimiterConfig(strategy=strategy, limit=limit, window_seconds=60.0)
    return RateLimiter(config, clock=clock), clock


@pytest.mark.parametrize("strategy", [Strategy.SLIDING_WINDOW, Strategy.TOKEN_BUCKET])
def test_two_clients_have_separate_budgets(strategy):
    limiter, _ = make_limiter(strategy, limit=2)

    assert limiter.allow("client-a", "chat")
    assert limiter.allow("client-a", "chat")
    assert not limiter.allow("client-a", "chat")

    assert limiter.allow("client-b", "chat")
    assert limiter.allow("client-b", "chat")
    assert not limiter.allow("client-b", "chat")


@pytest.mark.parametrize("strategy", [Strategy.SLIDING_WINDOW, Strategy.TOKEN_BUCKET])
def test_two_resources_of_one_client_have_separate_budgets(strategy):
    limiter, _ = make_limiter(strategy, limit=1)

    assert limiter.allow("client-a", "chat")
    assert not limiter.allow("client-a", "chat")
    assert limiter.allow("client-a", "embeddings")
    assert not limiter.allow("client-a", "embeddings")


def test_each_key_keeps_its_own_statistics():
    limiter, _ = make_limiter(Strategy.SLIDING_WINDOW, limit=1)
    limiter.check("client-a", "chat")
    limiter.check("client-a", "chat")
    limiter.check("client-b", "chat")

    a = limiter.stats("client-a", "chat")
    b = limiter.stats("client-b", "chat")

    assert (a.accepted_requests, a.rejected_requests) == (1, 1)
    assert (b.accepted_requests, b.rejected_requests) == (1, 0)


def test_keys_lists_every_tracked_pair():
    limiter, _ = make_limiter(Strategy.SLIDING_WINDOW, limit=1)
    limiter.check("client-a", "chat")
    limiter.check("client-a", "embeddings")
    limiter.check("client-b", "chat")

    assert sorted(limiter.keys()) == [
        ("client-a", "chat"),
        ("client-a", "embeddings"),
        ("client-b", "chat"),
    ]
