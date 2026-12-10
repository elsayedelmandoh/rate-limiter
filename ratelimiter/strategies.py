"""The two rate-limiting strategies, behind one small interface.

Both classes are single-key: they hold the state for one (client, resource)
pair and know nothing about locking. The limiter owns one lock per key and
calls into these objects only while holding it, so the algorithms themselves
stay free of concurrency code and easy to test.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Deque, NamedTuple, Protocol, Tuple


class Outcome(NamedTuple):
    """What one strategy decided for one request."""

    allowed: bool
    remaining: int
    retry_after: float


class StrategyState(Protocol):
    """The interface the limiter needs from a strategy."""

    name: str
    limit: int

    def check(self, now: float, cost: int) -> Outcome:
        """Decide one request of ``cost`` units at time ``now``."""

    def remaining(self, now: float) -> int:
        """Capacity left without consuming any of it."""


class SlidingWindow:
    """Sliding-window log.

    Keeps a timestamp for every accepted request and drops the ones that have
    aged out of the window. A request is accepted when the capacity still in
    the window plus its own cost fits under the limit.
    """

    name = "sliding_window"

    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit = int(limit)
        self.window_seconds = float(window_seconds)
        self._log: Deque[Tuple[float, int]] = deque()
        self._used = 0

    def _evict(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._log and self._log[0][0] <= cutoff:
            _, cost = self._log.popleft()
            self._used -= cost

    def check(self, now: float, cost: int) -> Outcome:
        self._evict(now)
        if cost > self.limit:
            # Waiting cannot help: one request is bigger than the whole window.
            return Outcome(False, max(0, self.limit - self._used), math.inf)
        if self._used + cost <= self.limit:
            self._log.append((now, cost))
            self._used += cost
            return Outcome(True, self.limit - self._used, 0.0)
        # How long until enough of the oldest requests age out.
        need = self._used + cost - self.limit
        freed = 0
        retry_after = math.inf
        for timestamp, entry_cost in self._log:
            freed += entry_cost
            if freed >= need:
                retry_after = max(0.0, timestamp + self.window_seconds - now)
                break
        return Outcome(False, max(0, self.limit - self._used), retry_after)

    def remaining(self, now: float) -> int:
        self._evict(now)
        return max(0, self.limit - self._used)


class TokenBucket:
    """Token bucket.

    Holds up to ``capacity`` tokens and refills continuously at
    ``refill_rate`` tokens per second. A request is accepted when the bucket
    holds enough tokens for its cost.
    """

    name = "token_bucket"

    def __init__(self, capacity: int, refill_rate: float, start: float = 0.0) -> None:
        self.limit = int(capacity)
        self.refill_rate = float(refill_rate)
        self._tokens = float(capacity)
        self._last_refill = float(start)

    def _refill(self, now: float) -> None:
        elapsed = now - self._last_refill
        if elapsed <= 0:
            return
        self._tokens = min(float(self.limit), self._tokens + elapsed * self.refill_rate)
        self._last_refill = now

    def check(self, now: float, cost: int) -> Outcome:
        self._refill(now)
        if cost > self.limit:
            # The bucket can never hold this much.
            return Outcome(False, int(self._tokens), math.inf)
        if self._tokens >= cost:
            self._tokens -= cost
            return Outcome(True, int(self._tokens), 0.0)
        missing = cost - self._tokens
        return Outcome(False, int(self._tokens), missing / self.refill_rate)

    def remaining(self, now: float) -> int:
        self._refill(now)
        return int(self._tokens)
