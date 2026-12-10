"""Rate limiter for a multi-tenant LLM API gateway.

Two strategies behind one interface:

    from ratelimiter import LimiterConfig, RateLimiter, Strategy

    limiter = RateLimiter(LimiterConfig(strategy=Strategy.TOKEN_BUCKET, limit=60, window_seconds=60))
    decision = limiter.check("client-a", "chat-completions", cost=1)
    if not decision:
        print("retry in", decision.retry_after, "seconds")
"""

from .clock import Clock, ManualClock, SystemClock
from .config import LimiterConfig, Strategy
from .decision import Decision
from .limiter import RateLimiter
from .stats import LimiterStats, StatsSnapshot

__all__ = [
    "Clock",
    "Decision",
    "LimiterConfig",
    "LimiterStats",
    "ManualClock",
    "RateLimiter",
    "StatsSnapshot",
    "Strategy",
    "SystemClock",
]

__version__ = "0.1.0"
