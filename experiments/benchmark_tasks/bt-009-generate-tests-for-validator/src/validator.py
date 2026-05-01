"""Simple input validator — no tests exist yet."""
from __future__ import annotations


def is_valid_email(address: str) -> bool:
    """Return True if address contains exactly one @ with non-empty parts."""
    parts = address.split("@")
    return len(parts) == 2 and bool(parts[0]) and bool(parts[1])


def is_positive_int(value: object) -> bool:
    """Return True if value is an int greater than zero."""
    return isinstance(value, int) and value > 0


def is_non_empty_string(value: object) -> bool:
    """Return True if value is a non-empty, non-whitespace-only str."""
    return isinstance(value, str) and bool(value.strip())
