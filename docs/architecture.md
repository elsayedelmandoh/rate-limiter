# Architecture

How `rate_limiter.py` works, and why each piece is where it is.

## Shape

One class, `RateLimiter`, chosen once with a strategy name:

```python
limiter = RateLimiter(strategy="policy_a")   # or "policy_b"
```

`check()` is the only request path. It takes the key (`client_id`, `endpoint`)
and the policy parameters for that call (`limit` and `window_ms` for policy A,
`capacity` and `refill_rate` for policy B), and returns a three-tuple:
`(allowed, remaining, reset_after_ms)`.

The parameters arrive per call rather than at construction because the starter
interface is shaped that way: the server passes the same values on every
request, and a test can pass different ones per key.

## State

`self._state` maps `(client_id, endpoint)` to whatever that policy needs:

| Policy | Value stored | Meaning |
| --- | --- | --- |
| `policy_a` | `list[int]` | timestamps in ms of the accepted requests still inside the window |
| `policy_b` | `tuple[float, int]` | `(tokens, last_refill_ms)` |

A key is created on first use and never removed, which is what `active_keys`
counts. Nothing is shared between keys, so client isolation and endpoint
isolation fall out of the key shape rather than out of extra checks.

## Policy A: sliding window

On every request:

1. `now = int(time.time() * 1000)`.
2. Drop entries with `timestamp <= now - window_ms`.
3. Accept if fewer than `limit` entries remain, and append `now` when accepted.
4. `remaining = max(0, limit - len(window))`.
5. `reset_after_ms = window[0] + window_ms - now` if the window is non-empty,
   else `0`.

Step 5 is the part worth reading twice: it is the time until the **oldest
entry still in the window** leaves it, and it is reported whether the request
was accepted or rejected. After an accepted request the oldest entry is usually
the newest one, so an accepted request can report the full window. After a
rejection the oldest entry is the one whose expiry frees a slot, so the number
is the actual wait.

Because the window is a log of real timestamps rather than fixed buckets, a
burst at the end of one window cannot slip through beside a burst at the start
of the next. The price is memory: up to `limit` entries per key, and `pop(0)`
on a list is O(n) per expiry.

## Policy B: token bucket

On every request:

1. `now = int(time.time() * 1000)`.
2. On first use the bucket starts full: `tokens = capacity`, `last = now`.
3. Otherwise refill: `tokens = min(capacity, tokens + elapsed_ms / 1000 *
   refill_rate)`.
4. Accept if `tokens >= 1`, and spend one token.
5. `remaining = int(tokens)` after the decision.
6. `reset_after_ms` is `0` when the request was accepted. When it was
   rejected it is `ceil((1 - tokens) / refill_rate * 1000)`: the time until the
   bucket holds one whole token again. With `refill_rate = 0` it stays `0`,
   because a bucket that never refills has no recovery time to report.

Refill happens on read, so an idle key costs nothing until it is used again.
Memory is two numbers per key regardless of `capacity`.

## Concurrency

`check()` takes one `threading.Lock` around the whole decision and around the
counter update. That is the simplest model that satisfies the requirement:
state for a key is never observed mid-update, and `stats()` cannot report a
rejection the policy never made. The trade-off is throughput: every request
waits for every other request. A production version would keep a lock per key
(and a short lock around the map) so different clients do not serialise, but
the starter interface makes one instance serve all keys and the project's
traffic is small enough that a single lock is the right call here.

## Statistics

Two counters, `total_allowed` and `total_rejected`, incremented inside the same
critical section as the decision, plus `active_keys = len(self._state)` and the
strategy name. `stats()` takes the lock before reading them.

## The gateway

`server.py` builds one `RateLimiter` at import time from the `STRATEGY`
environment variable, and calls `check()` from two routes, `/v1/chat` and
`/v1/complete`, using the request path as the endpoint and the `X-Client-ID`
header as the client. A refusal becomes `429`; every response carries the
remaining capacity, the reset time and the active policy as headers. `GET
/stats` returns the statistics dictionary as JSON.

## Limits of this design

- **Single process.** State lives in memory, so two gateway processes each have
  their own budget. A shared deployment would need the same interface over
  Redis or similar.
- **Wall clock.** `time.time()` can jump if the host clock is adjusted, which
  would let entries expire early or late. `time.monotonic()` would avoid that,
  at the cost of timestamps that no longer mean anything to a client.
- **No key eviction.** Keys accumulate for every client and endpoint pair ever
  seen. A long-lived gateway would add an idle sweeper.
- **`reset_after_ms` has no "never" value.** Both policies use `0` for "no
  recovery time to report", which covers the accepted case, the empty window
  and the `refill_rate = 0` case.
