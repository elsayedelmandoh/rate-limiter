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

`rate_limiter.py` implements the starter interface the LeetCode project editor gives you: `RateLimiter(strategy)` with `check(client_id, endpoint, limit, window_ms, capacity, refill_rate)` returning `(allowed, remaining, reset_after_ms)`, plus `stats()`.

- **Policy A (sliding window).** Keeps a timestamp log per `(client_id, endpoint)`. On each request it drops entries older than `window_ms`, accepts while the log holds fewer than `limit` entries, and reports the capacity left. `reset_after_ms` is the time until the oldest entry still in the window leaves it, whether the request was accepted or not.
- **Policy B (token bucket).** Keeps a token count and a last-refill timestamp per key. Tokens grow with elapsed time at `refill_rate` per second up to `capacity`, and an accepted request spends one. `reset_after_ms` is `0` when the request was accepted, and the time until the bucket holds one whole token when it was rejected.
- **Per-key state.** Every `(client_id, endpoint)` pair has its own state, so one client's traffic cannot move another client's numbers, and two endpoints of one client never share a budget.
- **Thread safety.** One lock around the decision and the statistics update, so concurrent requests see a consistent state and the counters always match the decisions.
- **Statistics.** `stats()` reports the active policy, total allowed, total rejected and the number of keys being tracked.
- **The gateway around it.** `server.py` exposes `POST /v1/chat`, `POST /v1/complete` and `GET /stats`, returns `429` when a request is refused, and puts `X-RateLimit-Remaining`, `X-RateLimit-Reset-Ms` and `X-RateLimit-Policy` on every response.

`server.py`, `test_client.py` and `test_rate_limiter.py` are the project's own harness files, unmodified.

## Project layout

```
rate_limiter.py       the limiter: policy_a (sliding window) and policy_b (token bucket)
server.py             the aiohttp gateway, unmodified
test_rate_limiter.py  public unit tests, unmodified
test_client.py        end-to-end smoke test against the server, unmodified
requirements.txt      aiohttp, httpx
docs/                 design notes and API reference
```

## Setup

```bash
pip install -r requirements.txt
```

Run the public unit tests (no server needed):

```bash
python -m unittest test_rate_limiter -v
```

Run the gateway and the smoke test against it, once per policy:

```bash
STRATEGY=policy_a python server.py          # in one terminal
python test_client.py                        # in another

STRATEGY=policy_b python server.py
python test_client.py
```

`test_client.py` expects a fresh server, so restart it between runs.

## Results

- `python -m unittest test_rate_limiter -v`: **all 6 public tests pass** — exact limit then reject, initial burst then reject, client isolation, endpoint isolation, and the statistics for both policies.
- `test_client.py` against a live server: **ALL TESTS PASSED** for `policy_a` and for `policy_b`. The policy_a run checks the burst limit, client and endpoint isolation, recovery after the window passes, and the final stats (`total_allowed` 8, `total_rejected` 1, `active_keys` 3). The policy_b run checks the burst limit, isolation, refill after waiting, and the final stats (`total_allowed` 9, `total_rejected` 2, `active_keys` 3).

## Docs

- [Architecture](docs/architecture.md) — the two policies, the return contract, the locking model, and the limits of this design.
- [API reference](docs/api.md) — `RateLimiter`, its methods, and the HTTP endpoints.

## Contributing

Solo practice repo. If that changes, open an issue before a pull request.

## Author

**Elsayed Elmandoh** — AI engineer, finishing an MSc in AI and Data Science at Queen's University.

- Portfolio: [elsayedelmandoh.github.io](https://elsayedelmandoh.github.io/)
- GitHub: [@elsayedelmandoh](https://github.com/elsayedelmandoh)
