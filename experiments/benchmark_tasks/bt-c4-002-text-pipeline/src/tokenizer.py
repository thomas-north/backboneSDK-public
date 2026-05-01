"""Tokenizer — word-level text utilities."""


def count_words(text: str) -> int:
    """Return the number of whitespace-separated words in text.

    BUG: returns character count instead of word count.
    """
    return len(text)


def words(text: str) -> list:
    """Return the list of whitespace-separated words."""
    return text.split()
