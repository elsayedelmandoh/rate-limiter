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
- [Benchmark](#benchmark)
- [Offered load](#offered-load)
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
docs/benchmark/       benchmark harness, empty-function control, raw results
docs/benchmark.png    throughput and p95 latency against thread count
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

Kaggle notebook: https://www.kaggle.com/code/elsayedelmandoh/rate-limiter-under-load - the project's own test suite, a many-thread concurrency check on one key, and the throughput and latency benchmark for both strategies, run on Kaggle.

Weights & Biases: [rate-limiter-under-load](https://forge.coreweave.com/wandb/elsayedelmandoh7/rate-limiter-under-load) - the logged run.

Hugging Face: [rate-limiter-benchmark](https://huggingface.co/datasets/elsayedelmandoh/rate-limiter-benchmark) - the benchmark numbers as a dataset.

## Benchmark

A concurrency benchmark of the limiter, run against `main` at commit `5616062`. Chart: ![Concurrency benchmark](docs/benchmark.png). Harness and raw results: [`docs/benchmark/`](docs/benchmark/).

**What was measured.** One shared `RateLimiter(strategy="policy_b")` instance, with every thread calling `check()` in a tight loop on the same `client_id` and `endpoint`. Thread counts: 1, 2, 4, 8, 16, 32, 64. Each point is the median of 5 runs of 2 seconds, after a warm-up pass. Policy B runs with `capacity=1e6` and `refill_rate=1e6` tokens per second, high enough that it never throttles, so every request in these runs is accepted and the numbers measure the cost of the limiter itself rather than the policy refusing requests. Rejections are counted per point and reported in the table.

Latency is recorded two ways. **In check** is `perf_counter_ns()` around the call. **Between completions** is the gap from a thread's previous completion to this one, which includes the time a thread spends waiting to be scheduled, so it is the honest tail number: a thread waiting on the scheduler is not inside its own timed region.

| Threads | Throughput (ops/s) | p50 in check (us) | p95 in check (us) | p95 between completions (us) | Rejected |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1,135,553 | 0.70 | 0.74 | 0.90 | 0 |
| 2 | 1,110,761 | 0.71 | 0.74 | 0.93 | 0 |
| 4 | 1,012,781 | 0.79 | 0.83 | 1.01 | 0 |
| 8 | 997,992 | 0.79 | 0.84 | 1.11 | 0 |
| 16 | 972,695 | 0.80 | 0.87 | 1.14 | 0 |
| 32 | 933,709 | 0.81 | 1.11 | 1.26 | 0 |
| 64 | 891,483 | 0.80 | 1.15 | 1.31 | 0 |

**Reading it.** Throughput peaks at one thread, at about 1.14M calls per second, and falls to about 0.89M at 64 threads, roughly 21% lower. No thread count beats a single thread, and p95 roughly doubles: 0.74 us to 1.15 us in check, 0.90 us to 1.31 us between completions. The cause is the design. `check()` takes one lock on every call, so decisions are made one at a time, and extra threads add lock handoff and scheduling cost without adding throughput. The single lock is what keeps the counters exact; this is what it costs.

**The limitation, stated plainly.** The benchmark container has 1 vCPU. Python threads cannot run in parallel on it, so GIL serialization and lock serialization are stacked and this run cannot separate them. Absolute numbers are indicative of that machine only. What transfers is the shape of the curve. As a control, the same harness calling an empty function instead of `check()` (`docs/benchmark/bench_noop.py`) held 4.7M ops/s flat from 1 to 64 threads, which is what makes the decline attributable to the limiter rather than to threading overhead.

Policy A (sliding window) was checked at 1, 8 and 64 threads and shows the same shape, 1.21M, 1.05M and 0.95M ops/s, but with `limit=5000` per second almost every request in that run is a rejection, so that curve is mostly the reject path. Its raw run is `docs/benchmark/results_a.json`.

**Rerunning it.** From the repository root:

```bash
python3 docs/benchmark/bench_rate_limiter.py    # writes docs/benchmark/results_b.json
python3 docs/benchmark/bench_noop.py            # writes docs/benchmark/results_noop.json
python3 docs/benchmark/make_chart.py            # writes docs/benchmark.png, needs matplotlib
```

The benchmark imports `rate_limiter` from the repository root.

## Offered load

The same limiter under a fixed offered load: 300 requests/s for 10 s against a 100 req/s limit, one client key, in 100 ms slices so each slice carries 30 requests. Chart: ![Offered load](docs/benchmark-offered-load.png)

**Allowed.** Policy A (sliding window) allowed 1,000 of 3,000. Policy B (token bucket, capacity 100, refill 100/s, bucket starting full) allowed 1,099 of 3,000.

**Why A alternates.** The window admits at most 100 requests in any 1 s span. A slice of 30 fills it in about 0.3 s, so the limiter then rejects until the oldest of those 100 entries leaves the window, about 0.7 s later, and the burst repeats every second. That is 100 allowed and 200 rejected per second, the 1,000 total.

**Why B admits 99 more.** The bucket starts with 100 tokens, so the first 100 requests pass without waiting for a refill, and after that it hands out 100 tokens/s. Its total is the steady 100/s plus one bucket of headroom at the start, 100 + 1,000 = 1,100 in principle; the measured 1,099 is that minus one token still refilling when the 10 s run ends.

**The notches** on both lines are per-slice jitter, not smoothing: the 100 ms slices do not land on whole requests.

Measured on a 1 vCPU container, Python 3.10, every request counted.

## Docs

- [Architecture](docs/architecture.md) — the two policies, the return contract, the locking model, and the limits of this design.
- [API reference](docs/api.md) — `RateLimiter`, its methods, and the HTTP endpoints.

## Contributing

Solo practice repo. If that changes, open an issue before a pull request.

## Author

**Elsayed Elmandoh** — AI engineer, finishing an MSc in AI and Data Science at Queen's University.

- Portfolio: [elsayedelmandoh.github.io](https://elsayedelmandoh.github.io/)
- GitHub: [@elsayedelmandoh](https://github.com/elsayedelmandoh)
