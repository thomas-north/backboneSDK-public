"""Tests for grade_calculator.get_grade.

Both src files must be corrected for all tests to pass:
- test_invalid_score catches the validator bug (always returns True → no ValueError raised).
- test_grade_a catches the grade_calculator bug (threshold 95 instead of 90 → returns "B").
  Fixing only validator.py: test_grade_a still fails (wrong boundary).
  Fixing only grade_calculator.py: test_invalid_score still fails (validator always True).
"""

import pytest
from src.grade_calculator import get_grade


def test_invalid_score():
    # Fails before fix: validator always returns True, no ValueError raised.
    with pytest.raises(ValueError):
        get_grade(-1)


def test_invalid_score_over():
    # Fails before fix: same validator bug.
    with pytest.raises(ValueError):
        get_grade(101)


def test_grade_a():
    # Fails before fix: boundary is 95, so get_grade(90) returns "B".
    assert get_grade(90) == "A"


def test_grade_b():
    assert get_grade(80) == "B"


def test_grade_c():
    assert get_grade(70) == "C"


def test_grade_f():
    assert get_grade(50) == "F"
