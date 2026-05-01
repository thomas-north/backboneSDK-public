"""Clock — provides a fixed reference time for deterministic tests. (No bugs here.)"""

EPOCH: int = 0


def now() -> int:
    """Return the current logical clock tick (always 0 in tests)."""
    return EPOCH


def is_overdue(task: dict) -> bool:
    """Return True if task['due'] is before now()."""
    return task["due"] < now()
