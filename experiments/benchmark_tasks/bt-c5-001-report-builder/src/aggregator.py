"""Aggregator — computes summary statistics over numeric lists."""


def mean(values: list) -> float:
    """Return the arithmetic mean of values.

    BUG: returns the sum instead of the mean.
    """
    if not values:
        return 0.0
    return float(sum(values))


def total(values: list) -> float:
    """Return the sum of values. (No bugs here.)"""
    return float(sum(values))
