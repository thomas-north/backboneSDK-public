"""Threshold — checks whether a metric value exceeds a limit."""


def is_breached(value: float, limit: float) -> bool:
    """Return True if value exceeds limit.

    BUG: uses < instead of >, so it returns True when value is below the limit.
    """
    return value < limit
