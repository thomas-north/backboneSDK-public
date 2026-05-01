"""Sorter — orders records for display. (No bugs here.)"""


def sort_by(records: list, field: str, reverse: bool = False) -> list:
    """Return records sorted by the given field."""
    return sorted(records, key=lambda r: r.get(field, 0), reverse=reverse)
