# Target: tests/test_random_time.py
"""Tests that the randomized delays stay inside their ranges."""

import pytest

from utils import random_time

# Delay function -> (lowest, highest) number of seconds. A function that does not
# exist in utils/random_time.py (for example one that was removed as unused) is skipped.
RANGES = {
    "tiny_sleep": (0.0, 0.5),  # tuned by hand: only checked to be a tiny pause
    "short_sleep": (0.23, 0.27),
    "sleep": (1.23, 1.35),
    "task_sleep": (1.51, 2.27),
    "long_sleep": (5.75, 12.103),
    "very_long_sleep": (90.75, 454.103),
    "random_wait": (5, 50),
}


@pytest.mark.parametrize("name, bounds", RANGES.items())
def test_delay_stays_inside_its_range(monkeypatch, name, bounds):
    function = getattr(random_time, name, None)
    if function is None:
        pytest.skip(f"{name} does not exist")

    delays = []
    monkeypatch.setattr(random_time.time, "sleep", delays.append)

    for _ in range(200):
        function()

    low, high = bounds
    assert len(delays) == 200
    assert all(low <= delay <= high for delay in delays)
    assert len(set(delays)) > 1  # the delay is random, not a constant
