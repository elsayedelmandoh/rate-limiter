# Rate Limiter

**LeetCode Project:** [Rate Limiter](https://leetcode.com/project/?detail=rate-limiter)

**Difficulty:** Easy · **Time limit:** 45 min · **Topics:** API Design, Backend, Concurrency, Infrastructure, System Design

## Contents

- [Overview](#overview)
- [What the page asks for](#what-the-page-asks-for)
- [What the problem tests](#what-the-problem-tests)
- [Edge cases the page calls out](#edge-cases-the-page-calls-out)
- [What's built](#whats-built)
- [Project layout](#project-layout)
- [Setup](#setup)
- [Results](#results)
- [Docs](#docs)
- [Contributing](#contributing)
- [Author](#author)

## Overview

The project page's background section, word for word:

> Build an in-memory rate limiter for an LLM API gateway where multiple clients share API resources. The limiter must prevent a single client from consuming excessive capacity while safely handling concurrent requests and shared state.

## What the page asks for

The task section, word for word:

> Implement a rate limiter with two configurable strategies: Sliding Window and Token Bucket. The limiter should maintain independent state for each client and resource, correctly determine whether each request should be accepted, and return the remaining capacity and estimated recovery time. The implementation must also maintain accurate statistics and remain correct under concurrent access.

Read as separate requirements, each one still in the page's own words:

| # | Requirement | Page wording |
| --- | --- | --- |
| 1 | Two configurable strategies, Sliding Window and Token Bucket | "two configurable strategies: Sliding Window and Token Bucket" |
| 2 | Independent state per client and per resource | "maintain independent state for each client and resource" |
| 3 | A decision on every request: accepted or not | "correctly determine whether each request should be accepted" |
| 4 | Return remaining capacity and estimated recovery time | "return the remaining capacity and estimated recovery time" |
| 5 | Accurate statistics | "maintain accurate statistics" |
| 6 | Correct under concurrent access | "remain correct under concurrent access" |

Nothing else is specified on the page. The method names, signatures and the exact shape of the returned decision come from the starter interface in the LeetCode editor, not from the description.

## What the problem tests

The page's own list:

- Implementing Sliding Window and Token Bucket rate-limiting algorithms
- Handling time-based expiration and continuous token refills
- Managing shared state and thread safety in a concurrent environment
- Applying basic locking and synchronization mechanisms
- Maintaining isolated state across clients and resources
- Handling edge cases such as rejected requests, exhausted capacity, and partial recovery
- Translating detailed algorithmic requirements into a reliable engineering implementation

## Edge cases the page calls out

The page names these explicitly, in the tests list:

- **Rejected requests** — a request over the limit is refused, and the refusal itself is correct behaviour, not an error.
- **Exhausted capacity** — a key with nothing left must report that state rather than accepting or crashing.
- **Partial recovery** — capacity that has only partly come back. A sliding window frees a slot when the oldest request ages out; a token bucket refills continuously, so "partly recovered" has to be representable.

Also implied by the requirements, though not listed as edge cases: a client that has never been seen before (fresh state), and two resources under the same client that must not share a budget.

## What's built

A Python package that implements all six requirements, not a sketch of them.

- **Two strategies behind one interface.** `SlidingWindow` keeps a timestamped log per key and expires entries as they age out. `TokenBucket` keeps a token count and a last-refill time and refills continuously. `RateLimiter` picks one from config and never branches per request.
- **Per `(client, resource)` state.** Every key gets its own strategy state and its own counters, so one client's traffic cannot move another's numbers and two resources of one client never share a budget.
- **One decision type.** `Decision` carries accepted/refused, remaining capacity and the estimated recovery time in seconds (`retry_after`), plus a `retry_after_ms` helper for a `Retry-After` header.
- **Real locking.** A short lock around the key map, one lock per key, and the decision and its statistics update inside the same critical section. Different keys never block each other.
- **Statistics.** Accepted and rejected requests and capacity, per key and aggregated with optional client and resource filters, plus `rejection_rate`.
- **Injectable clock.** The algorithms never read the system clock, so tests move time forward instantly instead of sleeping.

## Project layout

```
ratelimiter/
  clock.py        Clock protocol, SystemClock, ManualClock
  config.py       Strategy enum, LimiterConfig
  decision.py     Decision returned per request
  strategies.py   SlidingWindow and TokenBucket
  stats.py        Counters and immutable snapshots
  limiter.py      RateLimiter: keys, locks, stats, public API
tests/            unit, isolation, statistics and concurrency tests
examples/         gateway simulation under load
docs/             architecture notes and API reference
```

## Setup

Requires Python 3.10 or newer. No runtime dependencies.

```bash
# with uv
uv run pytest

# or with plain Python
python -m pytest
```

Run the gateway simulation:

```bash
python -m examples.gateway_demo
```

Use it:

```python
from ratelimiter import LimiterConfig, RateLimiter, Strategy

limiter = RateLimiter(
    LimiterConfig(strategy=Strategy.TOKEN_BUCKET, limit=60, window_seconds=60)
)

decision = limiter.check("acme", "chat-completions", cost=1)
if not decision:
    print(f"retry in {decision.retry_after:.2f}s, {decision.remaining} left")
```

## Results

- `python -m pytest`: **33 tests pass**, covering the accept/refuse boundary of
  both strategies, time-based recovery, partial recovery, oversized requests,
  key isolation, counter accuracy and concurrent access.
- `python -m examples.gateway_demo`: 4 clients × 2 resources × 30 requests with
  a limit of 10 per 60s gives 64 accepted and 56 rejected out of 120 for both
  strategies. The difference shows in the recovery estimate: the sliding window
  reports the full 60s wait, the token bucket reports 6s because it refills
  continuously.
- The concurrency tests freeze the clock, fire 1000 requests at one key from 40
  threads, and assert the accepted count is exactly the limit.

## Docs

- [Architecture](docs/architecture.md) — the strategies, the locking model, how
  recovery time is computed, and the limits of the design.
- [API reference](docs/api.md) — every public class and method.

## Contributing

Solo practice repo. If that changes, open an issue before a pull request.

## Author

**Elsayed Elmandoh** — AI engineer, finishing an MSc in AI and Data Science at Queen's University.

- Portfolio: [elsayedelmandoh.github.io](https://elsayedelmandoh.github.io/)
- GitHub: [@elsayedelmandoh](https://github.com/elsayedelmandoh)
