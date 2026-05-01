"""Aggregator — summarises a series of metric readings. (No bugs here.)"""


def average(values: list) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def peak(values: list) -> float:
    return max(values) if values else 0.0
