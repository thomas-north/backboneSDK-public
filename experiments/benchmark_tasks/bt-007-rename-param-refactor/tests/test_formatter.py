from src.formatter import truncate, pad_right


def test_truncate_short():
    assert truncate("hello", 80) == "hello"


def test_truncate_long():
    result = truncate("a" * 100, 80)
    assert len(result) == 80
    assert result.endswith("…")


def test_pad_right():
    assert pad_right("hi", 5) == "hi   "


def test_pad_right_custom_char():
    assert pad_right("hi", 5, "-") == "hi---"
