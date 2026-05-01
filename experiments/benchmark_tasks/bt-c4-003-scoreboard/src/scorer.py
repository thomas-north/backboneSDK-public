"""Scorer — computes statistics over a list of numeric scores."""


def average(scores: list) -> float:
    """Return the mean of scores.

    BUG: adds 1 to the result (off-by-one error).
    """
    if not scores:
        return 0.0
    return sum(scores) / len(scores) + 1
