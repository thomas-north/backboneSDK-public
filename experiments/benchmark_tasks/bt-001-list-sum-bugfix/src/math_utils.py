"""Utility math functions."""


def list_sum(numbers: list[int]) -> int:
    """Return the sum of a list of integers.

    BUG: off-by-one — skips the last element.
    """
    total = 0
    for i in range(len(numbers) - 1):  # should be range(len(numbers))
        total += numbers[i]
    return total
