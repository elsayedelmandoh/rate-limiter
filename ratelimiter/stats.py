"""Counters kept per (client, resource) key.

The limiter updates these inside the same critical section as the decision,
so a snapshot can never disagree with the decisions that produced it.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LimiterStats:
    """Mutable counters for one key. Guarded by the key's lock."""

    accepted_requests: int = 0
    rejected_requests: int = 0
    accepted_cost: int = 0
    rejected_cost: int = 0

    def record_allowed(self, cost: int) -> None:
        self.accepted_requests += 1
        self.accepted_cost += cost

    def record_rejected(self, cost: int) -> None:
        self.rejected_requests += 1
        self.rejected_cost += cost

    def snapshot(self) -> "StatsSnapshot":
        return StatsSnapshot(
            accepted_requests=self.accepted_requests,
            rejected_requests=self.rejected_requests,
            accepted_cost=self.accepted_cost,
            rejected_cost=self.rejected_cost,
        )


@dataclass(frozen=True)
class StatsSnapshot:
    """Immutable totals for one key, or for a filtered group of keys."""

    accepted_requests: int = 0
    rejected_requests: int = 0
    accepted_cost: int = 0
    rejected_cost: int = 0

    @property
    def total_requests(self) -> int:
        return self.accepted_requests + self.rejected_requests

    @property
    def rejection_rate(self) -> float:
        total = self.total_requests
        if total == 0:
            return 0.0
        return self.rejected_requests / total

    def as_dict(self) -> dict:
        return {
            "accepted_requests": self.accepted_requests,
            "rejected_requests": self.rejected_requests,
            "accepted_cost": self.accepted_cost,
            "rejected_cost": self.rejected_cost,
            "total_requests": self.total_requests,
            "rejection_rate": self.rejection_rate,
        }
