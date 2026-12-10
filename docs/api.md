# API reference

Everything importable from `ratelimiter`.

## `RateLimiter`

```python
RateLimiter(config: LimiterConfig, clock: Clock | None = None)
```

One instance holds the state for every client and resource it has seen. Pass a
`clock` only in tests; the default is `SystemClock`.

### `check(client, resource, cost=1) -> Decision`

Decides one request and records it. `cost` is the capacity the request
consumes: 1 for a plain call, more for an expensive one. Raises `ValueError`
for an empty `client` or `resource`, or a `cost` that is not a positive
integer.

```python
decision = limiter.check("acme", "chat-completions", cost=1)
if not decision:
    return 429, {"retry_after": decision.retry_after}
```

### `allow(client, resource, cost=1) -> bool`

The same thing when only the yes/no matters.

### `remaining(client, resource) -> int`

Capacity left for a key, without consuming any of it.

### `stats(client=None, resource=None) -> StatsSnapshot`

Totals for one key, one client, one resource, or everything. Both filters are
optional and combine.

### `reset(client=None, resource=None) -> int`

Forgets the state of the matching keys and returns how many were removed.
Statistics go with the state.

### `keys() -> list[tuple[str, str]]`

Every `(client, resource)` pair currently tracked.

### `config -> LimiterConfig`

The configuration the limiter was built with.

## `LimiterConfig`

```python
LimiterConfig(strategy=Strategy.SLIDING_WINDOW, limit=10, window_seconds=60.0, refill_rate=None)
```

| Field | Meaning |
| --- | --- |
| `strategy` | `Strategy.SLIDING_WINDOW` or `Strategy.TOKEN_BUCKET` |
| `limit` | Requests per window (sliding window) or bucket capacity (token bucket) |
| `window_seconds` | Window length, and the basis for the default refill rate |
| `refill_rate` | Tokens per second for the token bucket; defaults to `limit / window_seconds` |

Invalid values raise `ValueError` at construction, not at the first request.

## `Decision`

Frozen dataclass returned by `check`. Truthy when the request was accepted.

| Field | Meaning |
| --- | --- |
| `allowed` | Whether the request was accepted |
| `client`, `resource` | The key the decision belongs to |
| `strategy` | Which strategy produced it (`"sliding_window"` / `"token_bucket"`) |
| `cost` | What the request asked for |
| `limit` | The configured limit |
| `remaining` | Capacity left after the decision |
| `retry_after` | Seconds until the same request would fit; `0.0` when allowed, `math.inf` when it can never fit |

`retry_after_ms` is the same value in milliseconds. `as_dict()` returns a plain
mapping for an API response.

## `StatsSnapshot`

Frozen dataclass with `accepted_requests`, `rejected_requests`,
`accepted_cost`, `rejected_cost`, the derived `total_requests` and
`rejection_rate`, and `as_dict()`.

## Clocks

`Clock` is a protocol with one method, `now() -> float`. `SystemClock` uses
`time.monotonic()`. `ManualClock(start=0.0)` is moved by hand with
`advance(seconds)` and `set(seconds)`; both raise `ValueError` on a negative
value.
