"""A small simulation of an LLM gateway under load.

Run it from the repo root:

    python examples/gateway_demo.py

It fires concurrent requests for four clients against two resources, using
both strategies, and prints what the limiter decided.
"""

from __future__ import annotations

import threading

from ratelimiter import LimiterConfig, RateLimiter, Strategy

CLIENTS = ("acme", "globex", "initech", "umbrella")
RESOURCES = ("chat-completions", "embeddings")
REQUESTS_PER_CLIENT = 30


def run(strategy: Strategy, limit: int, window_seconds: float) -> RateLimiter:
    limiter = RateLimiter(
        LimiterConfig(strategy=strategy, limit=limit, window_seconds=window_seconds)
    )
    results = []

    def client_worker(client: str) -> None:
        for index in range(REQUESTS_PER_CLIENT):
            resource = RESOURCES[index % len(RESOURCES)]
            cost = 2 if index % 5 == 0 else 1
            decision = limiter.check(client, resource, cost=cost)
            results.append(decision)

    threads = [threading.Thread(target=client_worker, args=(client,)) for client in CLIENTS]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    print(f"\n{strategy.value}: limit={limit} per {window_seconds:g}s")
    for client in CLIENTS:
        for resource in RESOURCES:
            stats = limiter.stats(client, resource)
            print(
                f"  {client:<9} {resource:<18} "
                f"accepted={stats.accepted_requests:<3} "
                f"rejected={stats.rejected_requests:<3} "
                f"cost={stats.accepted_cost}"
            )
    blocked = [d for d in results if not d.allowed]
    if blocked:
        sample = blocked[0]
        print(
            f"  first rejection: {sample.client}/{sample.resource} "
            f"cost={sample.cost} retry_after={sample.retry_after:.3f}s"
        )
    totals = limiter.stats()
    print(
        f"  total: {totals.total_requests} requests, "
        f"{totals.accepted_requests} accepted, "
        f"{totals.rejected_requests} rejected"
    )
    return limiter


if __name__ == "__main__":
    run(Strategy.SLIDING_WINDOW, limit=10, window_seconds=60.0)
    run(Strategy.TOKEN_BUCKET, limit=10, window_seconds=60.0)
