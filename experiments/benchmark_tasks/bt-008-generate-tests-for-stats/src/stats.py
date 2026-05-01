"""Basic statistical functions — no tests exist yet."""
from __future__ import annotations

import statistics


def mean(values: list[float]) -> float:
    """Return arithmetic mean. Raises StatisticsError on empty input."""
    return statistics.mean(values)


def median(values: list[float]) -> float:
    """Return median. Raises StatisticsError on empty input."""
    return statistics.median(values)


def std_dev(values: list[float]) -> float:
    """Return population standard deviation. Raises StatisticsError if fewer than 2."""
    return statistics.pstdev(values)
