from src.math_utils import clamp


def test_within_range():
    assert clamp(5.0, 0.0, 10.0) == 5.0


def test_below_lo():
    assert clamp(-3.0, 0.0, 10.0) == 0.0


def test_above_hi():
    assert clamp(15.0, 0.0, 10.0) == 10.0


def test_at_boundary():
    assert clamp(0.0, 0.0, 10.0) == 0.0
    assert clamp(10.0, 0.0, 10.0) == 10.0
