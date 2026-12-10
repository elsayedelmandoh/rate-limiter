# Architecture

How the limiter is put together, and why each piece is where it is.

## Goal

One in-memory limiter in front of a multi-tenant LLM gateway. Every request
carries a client and a resource; the limiter answers accept or refuse, says how
much capacity is left, and estimates how long until the refused request would
fit. It has to stay correct when many threads call it at once.

## Module map

| Module | Holds |
| --- | --- |
| `ratelimiter/clock.py` | `Clock` protocol, `SystemClock`, `ManualClock` |
| `ratelimiter/config.py` | `Strategy` enum and `LimiterConfig` |
| `ratelimiter/decision.py` | `Decision`, the value returned per request |
| `ratelimiter/strategies.py` | `SlidingWindow` and `TokenBucket` |
| `ratelimiter/stats.py` | `LimiterStats` counters and `StatsSnapshot` |
| `ratelimiter/limiter.py` | `RateLimiter`: keys, locks, stats, public API |

The split matters: the strategies are single-key objects that know nothing
about locking, threading or statistics. That makes each algorithm small enough
to test directly, and it means adding a third strategy is one class with a
`check(now, cost)` method plus a branch in `RateLimiter._new_state`.

## The two strategies

### Sliding window

State is a log of accepted requests: `(timestamp, cost)` per entry, plus a
running total of the capacity still inside the window.

On each request:

1. Drop every entry whose timestamp is at or before `now - window_seconds`.
2. If `used + cost <= limit`, accept and append `(now, cost)`.
3. Otherwise refuse. The recovery time is the moment the oldest entries have
   aged out far enough to make room: walk the log from the oldest end,
   accumulate cost until the shortfall is covered, and take that entry's
   expiry time.

Because the window is a real log rather than fixed buckets, a burst at the end
of one minute cannot slip through next to a burst at the start of the next. The
cost is memory: up to `limit` entries per key, and each accepted request is one
tuple.

### Token bucket

State is a token count and the time of the last refill.

On each request:

1. Refill: `tokens = min(limit, tokens + (now - last) * rate)`, where `rate`
   defaults to `limit / window_seconds`.
2. If `tokens >= cost`, accept and subtract the cost.
3. Otherwise refuse. The recovery time is `(cost - tokens) / rate`.

The bucket allows a full burst of `limit` and then refills smoothly, so it
suits an API where occasional bursts are fine but the long-run average has to
hold. Memory is constant per key: two numbers, regardless of the limit.

### Same interface, different state

Both classes expose `check(now, cost) -> Outcome(allowed, remaining,
retry_after)` and `remaining(now)`. `RateLimiter` picks one at construction from
`LimiterConfig.strategy` and never branches per request.

## Time

The limiter never calls the clock itself. `RateLimiter` holds a `Clock` and
passes `clock.now()` into the strategy. In production that is
`SystemClock` (monotonic, so a wall-clock adjustment cannot hand out free
capacity). In tests it is `ManualClock`, so a 60-second window takes
microseconds to test and the results are exact instead of flaky.

## Concurrency

Two kinds of lock:

- **Map lock** (`RateLimiter._map_lock`): guards the dictionary of keys. Held
  only to create a key or to take a snapshot of the dictionary, never during a
  decision.
- **Per-key lock** (`_Entry.lock`): guards one key's strategy state and its
  counters. The whole read-modify-write of a request happens inside it.

So requests for the same `(client, resource)` serialise and see a consistent
state, while requests for different keys proceed in parallel. There is no
global lock on the request path, which is what keeps a busy client from
throttling everyone else's throughput.

The statistics update happens inside the same critical section as the
decision. That is deliberate: if counters were updated after the lock was
released, a snapshot taken mid-flight could report a rejection the strategy
never made, or miss an acceptance.

## Statistics

Each key keeps four counters: accepted and rejected requests, and the capacity
accepted and rejected. `RateLimiter.stats()` aggregates over an optional client
filter and an optional resource filter by walking the matching keys and taking
each key's lock briefly, one at a time. `reset()` removes keys entirely, so
their counters go with them.

## Recovery time

`Decision.retry_after` is in seconds:

- `0.0` when the request was accepted.
- The computed wait when it was refused and waiting helps.
- `math.inf` when the cost exceeds the whole limit or bucket capacity, because
  no amount of waiting makes a request that big fit.

`retry_after_ms` is provided for clients that want an integer to put in a
`Retry-After` header.

## Limits of this design

- **Single process.** State lives in memory, so two gateway processes each have
  their own budget. A shared deployment would need the same interface over
  Redis or similar; the strategy classes are the part that would move.
- **No eviction of idle keys.** Keys accumulate for every client and resource
  pair seen. `reset()` is manual. A long-lived gateway would add an idle
  sweeper.
- **Cost is caller-declared.** The limiter trusts the cost it is given; it does
  not know that a 4000-token completion is four times a 1000-token one unless
  the caller says so.

## Testing

`tests/` covers each strategy's accept/refuse boundary, time-based recovery,
partial recovery with fractional refill, oversized requests, key isolation,
counter accuracy and concurrent access from many threads. The concurrency
tests freeze the clock and assert that the number of accepted requests is
exactly the limit no matter how the threads interleave.
