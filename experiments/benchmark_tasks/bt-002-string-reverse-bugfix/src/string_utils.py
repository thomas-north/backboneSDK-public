"""String utility functions."""


def reverse_words(sentence: str) -> str:
    """Return sentence with word order reversed.

    BUG: reverses characters instead of words.
    """
    return sentence[::-1]  # should be " ".join(reversed(sentence.split()))
