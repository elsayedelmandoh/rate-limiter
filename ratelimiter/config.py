"""Configuration for a limiter instance."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Strategy(str, Enum):
    """The two strategies the project asks for."""

    SLIDING_WINDOW = "sliding_window"
    TOKEN_BUCKET = "token_bucket"


@dataclass(frozen=True)
class LimiterConfig:
    """Everything that decides how one limiter behaves.

    ``limit`` means the same thing in both strategies: the most capacity a
    single (client, resource) key may hold at once. For the sliding window it
    is requests per window, for the token bucket it is the bucket size.
    """

    strategy: Strategy = Strategy.SLIDING_WINDOW
    limit: int = 10
    window_seconds: float = 60.0
    refill_rate: float | None = None

    def __post_init__(self) -> None:
        if isinstance(self.strategy, str) and not isinstance(self.strategy, Strategy):
            object.__setattr__(self, "strategy", Strategy(self.strategy))
        if not isinstance(self.limit, int) or self.limit < 1:
            raise ValueError("limit must be a positive integer")
        if self.window_seconds <= 0:
            raise ValueError("window_seconds must be greater than zero")
        if self.refill_rate is not None and self.refill_rate <= 0:
            raise ValueError("refill_rate must be greater than zero when given")

    @property
    def tokens_per_second(self) -> float:
        """Token bucket refill speed. Defaults to limit / window_seconds."""

        if self.refill_rate is not None:
            return float(self.refill_rate)
        return self.limit / float(self.window_seconds)
