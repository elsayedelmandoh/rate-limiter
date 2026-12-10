# API reference

## `RateLimiter`

```python
RateLimiter(strategy: str = "policy_a")
```

`strategy` must be `"policy_a"` or `"policy_b"`; anything else raises
`ValueError`.

### `check(client_id, endpoint, limit, window_ms, capacity, refill_rate)`

```python
allowed, remaining, reset_after_ms = limiter.check(
    client_id="alice",
    endpoint="/v1/chat",
    limit=5,
    window_ms=10_000,
    capacity=5,
    refill_rate=0.5,
)
```

Runs the configured policy for the `(client_id, endpoint)` key and returns
`(allowed: bool, remaining: int, reset_after_ms: int)`.

| Parameter | Used by | Meaning |
| --- | --- | --- |
| `client_id` | both | first half of the key |
| `endpoint` | both | second half of the key |
| `limit` | policy A | most requests allowed inside the window |
| `window_ms` | policy A | window length in milliseconds |
| `capacity` | policy B | maximum tokens the bucket can hold |
| `refill_rate` | policy B | tokens added per second |

The parameters the active policy does not use are ignored, so the same call
shape works for both.

`remaining` is the capacity left after this decision. `reset_after_ms` is an
`int`:

- policy A: time until the oldest entry in the window leaves it, reported
  whether the request was accepted or rejected, and `0` when the window is
  empty.
- policy B: `0` when the request was accepted, otherwise the time until the
  bucket holds one whole token again.

### `policy_a_limit(client_id, endpoint, limit, window_ms)`

The sliding-window decision on its own, with the same return tuple. `check()`
calls it for you; it is public because the starter interface declares it.

### `policy_b_limit(client_id, endpoint, capacity, refill_rate)`

The token-bucket decision on its own, with the same return tuple.

### `stats() -> dict`

```python
{"strategy": "policy_a", "total_allowed": 3, "total_rejected": 1, "active_keys": 2}
```

`active_keys` is the number of `(client_id, endpoint)` pairs the limiter has
state for.

## The gateway

`server.py` reads `STRATEGY` (`policy_a` or `policy_b`, default `policy_a`)
and serves:

| Route | Method | Behaviour |
| --- | --- | --- |
| `/v1/chat` | POST | rate-limited completion; `200` with a JSON reply, or `429` |
| `/v1/complete` | POST | the same, as a second endpoint with its own budget |
| `/stats` | GET | the `stats()` dictionary |

Every rate-limited response carries `X-RateLimit-Remaining`,
`X-RateLimit-Reset-Ms` and `X-RateLimit-Policy`. The client is taken from the
`X-Client-ID` header, defaulting to `anonymous`. The server uses a limit of 5
per 10 seconds for policy A, and a capacity of 5 refilling at 0.5 tokens per
second for policy B.

## Tests

`test_rate_limiter.py` calls `RateLimiter` directly and needs no server:
`python -m unittest test_rate_limiter -v`.

`test_client.py` drives a running server over HTTP with `httpx`, checks the
burst limit, client and endpoint isolation, recovery after waiting, and the
final statistics, and prints `ALL TESTS PASSED`. It expects a fresh server,
because it asserts on counters that start at zero.
