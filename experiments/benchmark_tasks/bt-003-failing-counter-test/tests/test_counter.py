"""Counter tests — one intentionally failing test that must be fixed."""

from src.counter import Counter


def test_increment():
    c = Counter()
    c.increment()
    assert c.value == 1


def test_reset():
    c = Counter(10)
    c.reset()
    assert c.value == 0


def test_decrement_below_zero():
    # BUG in test: asserts wrong value — should be -1, not 0.
    c = Counter()
    c.decrement()
    assert c.value == 0  # wrong; fix to -1
