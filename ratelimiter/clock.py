"""Clocks used by the limiter.

The limiter never reads the system clock itself: it asks a Clock for the
current time. That keeps the algorithms testable, because a test can move
time forward instantly instead of sleeping.
"""

from __future__ import annotations

import threading
import time
from typing import Protocol


class Clock(Protocol):
    """Anything that can report the current time in seconds."""

    def now(self) -> float:
        """Seconds on a monotonic timeline."""


class SystemClock:
    """Real time that never jumps backwards."""

    def now(self) -> float:
        return time.monotonic()


class ManualClock:
    """A clock the caller moves by hand. Thread-safe."""

    def __init__(self, start: float = 0.0) -> None:
        self._seconds = float(start)
        self._lock = threading.Lock()

    def now(self) -> float:
        with self._lock:
            return self._seconds

    def advance(self, seconds: float) -> float:
        if seconds < 0:
            raise ValueError("time cannot move backwards")
        with self._lock:
            self._seconds += float(seconds)
            return self._seconds

    def set(self, seconds: float) -> float:
        if seconds < 0:
            raise ValueError("time must be non-negative")
        with self._lock:
            self._seconds = float(seconds)
            return self._seconds
