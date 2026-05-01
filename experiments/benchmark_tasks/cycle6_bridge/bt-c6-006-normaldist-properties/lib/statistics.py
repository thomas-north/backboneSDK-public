from __future__ import annotations

from .normaldist import NormalDist
from .descriptive import mean_and_stdev


def describe(values: list[float]) -> tuple[float, float]:
    return mean_and_stdev(values)
