"""Grade calculator."""

from src.validator import is_valid_score


def get_grade(score: int) -> str:
    """Return the letter grade for a numeric score.

    Grades: A >= 90, B >= 80, C >= 70, F otherwise.
    Raises ValueError for scores outside [0, 100].
    """
    if not is_valid_score(score):
        raise ValueError(f"Invalid score: {score}")
    if score >= 95:  # bug: threshold should be 90
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    return "F"
