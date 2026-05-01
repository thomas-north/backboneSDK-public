"""Tests for math_ops and calculator.

Both src files must be correct for all tests to pass:
- test_multiply catches the bug in math_ops.multiply.
- test_compound catches the bug in calculator.compound.
  Fixing only math_ops still leaves test_compound failing (compound still
  uses a+b+c directly).  Fixing only calculator.compound still leaves
  test_multiply failing (multiply still returns a+b).
"""

from src.math_ops import add, multiply
from src.calculator import compound


def test_add():
    assert add(2, 3) == 5


def test_multiply():
    # multiply(3, 4) currently returns 7 (3+4) instead of 12.
    assert multiply(3, 4) == 12


def test_compound():
    # compound(2, 3, 4): correct = multiply(2,3)+4 = 10.
    # With only math_ops fixed: compound still does 2+3+4 = 9.
    # With only calculator fixed: add(multiply(2,3), 4) = add(5, 4) = 9 (multiply still broken).
    assert compound(2, 3, 4) == 10


def test_compound_larger():
    assert compound(3, 5, 2) == 17  # 3*5 + 2
