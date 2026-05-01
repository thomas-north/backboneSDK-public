from src.string_utils import reverse_words


def test_two_words():
    assert reverse_words("hello world") == "world hello"


def test_three_words():
    assert reverse_words("one two three") == "three two one"


def test_single_word():
    assert reverse_words("python") == "python"
