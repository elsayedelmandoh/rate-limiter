import math
import time
import threading
from typing import Dict, Tuple, TypedDict

Key = Tuple[str, str]
Decision = Tuple[bool, int, int]


class StatsDict(TypedDict):
    strategy: str
    total_allowed: int
    total_rejected: int
    active_keys: int


class RateLimiter:
    def __init__(self, strategy: str = "policy_a"):
        if strategy not in ("policy_a", "policy_b"):
            raise ValueError(f"Unknown strategy: {strategy}")

        self.strategy = strategy
        self._lock = threading.Lock()

        # Generic per-key state store. You may choose any internal representation
        # that preserves the required behavior and return contract.
        self._state: Dict[Key, object] = {}

        self._total_allowed = 0
        self._total_rejected = 0

    def check(
        self,
        client_id: str,
        endpoint: str,
        limit: int,
        window_ms: int,
        capacity: int,
        refill_rate: float,
    ) -> Decision:
        """
        Run the configured policy and return (allowed, remaining, reset_after_ms).

        Policy A uses: limit, window_ms
        Policy B uses: capacity, refill_rate

        remaining:
            Remaining capacity after the current decision.

        reset_after_ms:
            Milliseconds until capacity becomes available again.
        """
        with self._lock:
            if self.strategy == "policy_a":
                result = self.policy_a_limit(client_id, endpoint, limit, window_ms)
            else:
                result = self.policy_b_limit(client_id, endpoint, capacity, refill_rate)

            if result[0]:
                self._total_allowed += 1
            else:
                self._total_rejected += 1

            return result

    def policy_a_limit(
        self,
        client_id: str,
        endpoint: str,
        limit: int,
        window_ms: int,
    ) -> Decision:
        """
        Policy A:
        For each (client_id, endpoint), allow at most `limit` requests during
        the most recent `window_ms` milliseconds.
        """
        now = int(time.time() * 1000)
        key = (client_id, endpoint)
        window = self._state.get(key)
        if window is None:
            window = []
            self._state[key] = window

        cutoff = now - window_ms
        while window and window[0] <= cutoff:
            window.pop(0)

        allowed = len(window) < limit
        if allowed:
            window.append(now)

        remaining = max(0, limit - len(window))

        if window:
            reset_after_ms = max(0, window[0] + window_ms - now)
        else:
            reset_after_ms = 0

        return (allowed, remaining, reset_after_ms)

    def policy_b_limit(
        self,
        client_id: str,
        endpoint: str,
        capacity: int,
        refill_rate: float,
    ) -> Decision:
        """
        Policy B:
        For each (client_id, endpoint), maintain a request budget with maximum
        size `capacity`. The budget increases over time at `refill_rate` units
        per second, up to `capacity`. Each accepted request consumes 1 unit.
        """
        now = int(time.time() * 1000)
        key = (client_id, endpoint)
        bucket = self._state.get(key)
        if bucket is None:
            tokens = float(capacity)
            last = now
        else:
            tokens, last = bucket
            elapsed_ms = max(0, now - last)
            tokens = min(float(capacity), tokens + (elapsed_ms / 1000.0) * refill_rate)

        if tokens >= 1.0:
            tokens -= 1.0
            allowed = True
        else:
            allowed = False

        self._state[key] = (tokens, now)

        remaining = int(tokens)
        if allowed:
            reset_after_ms = 0
        elif refill_rate > 0:
            reset_after_ms = int(math.ceil((1.0 - tokens) / refill_rate * 1000.0))
        else:
            reset_after_ms = 0

        return (allowed, remaining, reset_after_ms)

    def stats(self) -> StatsDict:
        """
        Return aggregate limiter statistics.

        active_keys counts tracked (client_id, endpoint) entries for the active
        policy state.
        """
        with self._lock:
            return {
                "strategy": self.strategy,
                "total_allowed": self._total_allowed,
                "total_rejected": self._total_rejected,
                "active_keys": len(self._state),
            }
