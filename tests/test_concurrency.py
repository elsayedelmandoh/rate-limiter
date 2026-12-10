"""The limiter must stay correct when many threads share one key."""

from __future__ import annotations

import threading

import pytest

from ratelimiter import LimiterConfig, ManualClock, RateLimiter, Strategy


def run_threads(target, count: int):
    barrier = threading.Barrier(count)
    errors = []

    def wrapped(index: int):
        try:
            barrier.wait(timeout=10)
            target(index)
        except BaseException as exc:  # pragma: no cover - surfaced through errors
            errors.append(exc)

    threads = [threading.Thread(target=wrapped, args=(i,)) for i in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert not any(thread.is_alive() for thread in threads)
    assert errors == []


@pytest.mark.parametrize("strategy", [Strategy.SLIDING_WINDOW, Strategy.TOKEN_BUCKET])
def test_accepted_requests_never_exceed_the_limit_under_contention(strategy):
    limit = 50
    threads = 40
    per_thread = 25
    clock = ManualClock()  # frozen, so no capacity comes back mid-test
    limiter = RateLimiter(
        LimiterConfig(strategy=strategy, limit=limit, window_seconds=60.0),
        clock=clock,
    )
    accepted = []
    lock = threading.Lock()

    def worker(_index: int) -> None:
        local = 0
        for _ in range(per_thread):
            if limiter.allow("client-a", "chat"):
                local += 1
        with lock:
            accepted.append(local)

    run_threads(worker, threads)

    total_accepted = sum(accepted)
    total_requests = threads * per_thread
    stats = limiter.stats("client-a", "chat")

    assert total_accepted == limit
    assert stats.accepted_requests == limit
    assert stats.rejected_requests == total_requests - limit
    assert stats.total_requests == total_requests


def test_one_key_never_blocks_or_charges_another():
    threads = 20
    limit = 5
    per_thread = 8
    clock = ManualClock()
    limiter = RateLimiter(
        LimiterConfig(strategy=Strategy.TOKEN_BUCKET, limit=limit, window_seconds=60.0),
        clock=clock,
    )
    accepted = {}
    lock = threading.Lock()

    def worker(index: int) -> None:
        client = f"client-{index}"
        local = 0
        for _ in range(per_thread):
            if limiter.allow(client, "chat"):
                local += 1
        with lock:
            accepted[client] = local

    run_threads(worker, threads)

    assert set(accepted) == {f"client-{index}" for index in range(threads)}
    assert all(count == limit for count in accepted.values())
    totals = limiter.stats()
    assert totals.accepted_requests == threads * limit
    assert totals.rejected_requests == threads * (per_thread - limit)


def test_statistics_match_the_decisions_under_contention():
    threads = 16
    per_thread = 30
    clock = ManualClock()
    limiter = RateLimiter(
        LimiterConfig(strategy=Strategy.SLIDING_WINDOW, limit=25, window_seconds=60.0),
        clock=clock,
    )

    def worker(_index: int) -> None:
        for _ in range(per_thread):
            limiter.check("client-a", "chat")

    run_threads(worker, threads)

    stats = limiter.stats("client-a", "chat")

    assert stats.accepted_requests == 25
    assert stats.total_requests == threads * per_thread
    assert stats.accepted_cost == 25
