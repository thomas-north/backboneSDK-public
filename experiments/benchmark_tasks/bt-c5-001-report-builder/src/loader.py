"""Loader — reads raw data records into memory. (No bugs here.)"""


def load_records(rows: list) -> list:
    """Accept a list of dicts and return a clean copy."""
    return [dict(r) for r in rows]
