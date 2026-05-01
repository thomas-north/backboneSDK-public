from src.math_utils import list_sum


def test_sum_single():
    assert list_sum([5]) == 5


def test_sum_multiple():
    assert list_sum([1, 2, 3]) == 6


def test_sum_empty():
    assert list_sum([]) == 0
