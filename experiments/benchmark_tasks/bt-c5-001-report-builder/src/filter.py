"""Filter — removes records that do not meet a condition. (No bugs here.)"""


def keep_positive(records: list, field: str) -> list:
    """Return only records where records[field] > 0."""
    return [r for r in records if r.get(field, 0) > 0]
