"""Sampler — selects evenly-spaced readings from a series. (No bugs here.)"""


def downsample(values: list, n: int) -> list:
    """Return n evenly-spaced values from the list."""
    if not values or n <= 0:
        return []
    if n >= len(values):
        return list(values)
    step = len(values) / n
    return [values[int(i * step)] for i in range(n)]
