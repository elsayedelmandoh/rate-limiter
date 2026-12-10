"""The limiter itself: per-key state, locking, decisions and statistics."""

from __future__ import annotations

import threading
from typing import Dict, List, Optional, Tuple

from .clock import Clock, SystemClock
from .config import LimiterConfig, Strategy
from .decision import Decision
from .stats import LimiterStats, StatsSnapshot
from .strategies import SlidingWindow, TokenBucket

Key = Tuple[str, str]


class _Entry:
    """Everything that belongs to one (client, resource) key."""

    __slots__ = ("lock", "state", "stats")

    def __init__(self, state, stats: LimiterStats) -> None:
        self.lock = threading.Lock()
        self.state = state
        self.stats = stats


class RateLimiter:
    """In-memory rate limiter for a multi-tenant API gateway.

    One instance holds the state for every client and resource it has seen.
    State is keyed by ``(client, resource)``, so two resources of the same
    client never share a budget and one client never touches another's.

    Concurrency model: a short lock around the state map (only taken when a
    key is created or the map is read) and one lock per key. A decision and
    its statistics update happen inside the key's lock, so the counters always
    match the decisions, and requests for different keys never block each
    other.
    """

    def __init__(self, config: LimiterConfig, clock: Optional[Clock] = None) -> None:
        if not isinstance(config, LimiterConfig):
            raise TypeError("config must be a LimiterConfig")
        self._config = config
        self._clock: Clock = clock if clock is not None else SystemClock()
        self._entries: Dict[Key, _Entry] = {}
        self._map_lock = threading.Lock()

    # -- configuration ---------------------------------------------------

    @property
    def config(self) -> LimiterConfig:
        return self._config

    # -- public API ------------------------------------------------------

    def check(self, client: str, resource: str, cost: int = 1) -> Decision:
        """Decide one request and record it.

        ``cost`` is how much capacity the request consumes: 1 for a plain
        request, more for an expensive call such as a long completion.
        """

        if not isinstance(cost, int) or isinstance(cost, bool) or cost < 1:
            raise ValueError("cost must be a positive integer")
        if not client:
            raise ValueError("client must be a non-empty string")
        if not resource:
            raise ValueError("resource must be a non-empty string")

        entry = self._entry((client, resource))
        with entry.lock:
            now = self._clock.now()
            outcome = entry.state.check(now, cost)
            if outcome.allowed:
                entry.stats.record_allowed(cost)
            else:
                entry.stats.record_rejected(cost)
            return Decision(
                allowed=outcome.allowed,
                client=client,
                resource=resource,
                strategy=self._config.strategy.value,
                cost=cost,
                limit=self._config.limit,
                remaining=outcome.remaining,
                retry_after=outcome.retry_after,
            )

    def allow(self, client: str, resource: str, cost: int = 1) -> bool:
        """Shorthand for callers that only need the yes/no."""

        return self.check(client, resource, cost).allowed

    def remaining(self, client: str, resource: str) -> int:
        """Capacity left for a key, without consuming any of it."""

        entry = self._entry((client, resource))
        with entry.lock:
            return entry.state.remaining(self._clock.now())

    def stats(
        self,
        client: Optional[str] = None,
        resource: Optional[str] = None,
    ) -> StatsSnapshot:
        """Totals for one key, one client, one resource, or everything."""

        entries = self._select(client, resource)
        totals = StatsSnapshot()
        for _, entry in entries:
            with entry.lock:
                snap = entry.stats.snapshot()
            totals = StatsSnapshot(
                accepted_requests=totals.accepted_requests + snap.accepted_requests,
                rejected_requests=totals.rejected_requests + snap.rejected_requests,
                accepted_cost=totals.accepted_cost + snap.accepted_cost,
                rejected_cost=totals.rejected_cost + snap.rejected_cost,
            )
        return totals

    def reset(self, client: Optional[str] = None, resource: Optional[str] = None) -> int:
        """Forget the state of matching keys. Returns how many were removed.

        Statistics go with the state: a reset key starts from zero.
        """

        with self._map_lock:
            keys = [key for key in self._entries if self._matches(key, client, resource)]
            for key in keys:
                del self._entries[key]
            return len(keys)

    def keys(self) -> List[Key]:
        """Every (client, resource) pair the limiter is tracking."""

        with self._map_lock:
            return list(self._entries)

    # -- internals -------------------------------------------------------

    def _new_state(self, now: float):
        config = self._config
        if config.strategy is Strategy.TOKEN_BUCKET:
            return TokenBucket(config.limit, config.tokens_per_second, now)
        return SlidingWindow(config.limit, config.window_seconds)

    def _entry(self, key: Key) -> _Entry:
        entry = self._entries.get(key)
        if entry is not None:
            return entry
        with self._map_lock:
            entry = self._entries.get(key)
            if entry is None:
                entry = _Entry(self._new_state(self._clock.now()), LimiterStats())
                self._entries[key] = entry
            return entry

    def _matches(self, key: Key, client: Optional[str], resource: Optional[str]) -> bool:
        return (client is None or key[0] == client) and (
            resource is None or key[1] == resource
        )

    def _select(self, client: Optional[str], resource: Optional[str]) -> List[Tuple[Key, _Entry]]:
        with self._map_lock:
            return [
                (key, entry)
                for key, entry in self._entries.items()
                if self._matches(key, client, resource)
            ]
