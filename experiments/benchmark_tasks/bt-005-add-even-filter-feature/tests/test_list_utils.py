from src.list_utils import filter_evens


def test_mixed():
    assert filter_evens([1, 2, 3, 4, 5, 6]) == [2, 4, 6]


def test_all_odd():
    assert filter_evens([1, 3, 5]) == []


def test_empty():
    assert filter_evens([]) == []


def test_negatives():
    assert filter_evens([-2, -1, 0]) == [-2, 0]
