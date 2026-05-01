from __future__ import annotations


def mean_and_stdev(values: list[float]) -> tuple[float, float]:
    return (0.0, sum(values) / len(values))
