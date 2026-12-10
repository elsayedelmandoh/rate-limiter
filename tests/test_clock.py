"""The injectable clock."""

from __future__ import annotations

import pytest

from ratelimiter import ManualClock, SystemClock


def test_manual_clock_advances_and_sets():
    clock = ManualClock(start=5.0)
    assert clock.now() == 5.0
    assert clock.advance(2.5) == 7.5
    assert clock.now() == 7.5
    assert clock.set(0.0) == 0.0
    assert clock.now() == 0.0


def test_manual_clock_refuses_to_go_backwards():
    clock = ManualClock(start=10.0)
    with pytest.raises(ValueError):
        clock.advance(-1.0)
    with pytest.raises(ValueError):
        clock.set(-1.0)


def test_system_clock_is_monotonic():
    clock = SystemClock()
    first = clock.now()
    second = clock.now()
    assert second >= first
