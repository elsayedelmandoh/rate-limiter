"""The answer the limiter returns for one request."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Decision:
    """Whether one request was accepted, and what is left afterwards.

    ``retry_after`` is the estimated recovery time in seconds: how long until
    the same request would fit again. It is ``0.0`` when the request was
    accepted and ``math.inf`` when the cost can never fit under the limit.
    """

    allowed: bool
    client: str
    resource: str
    strategy: str
    cost: int
    limit: int
    remaining: int
    retry_after: float

    def __bool__(self) -> bool:
        """``if limiter.check(...):`` reads naturally."""

        return self.allowed

    @property
    def retry_after_ms(self) -> float:
        """Recovery time in milliseconds, for clients that want an integer."""

        return self.retry_after * 1000.0

    def as_dict(self) -> dict:
        """Plain mapping, ready to serialise in an API response."""

        return {
            "allowed": self.allowed,
            "client": self.client,
            "resource": self.resource,
            "strategy": self.strategy,
            "cost": self.cost,
            "limit": self.limit,
            "remaining": self.remaining,
            "retry_after": self.retry_after,
        }
