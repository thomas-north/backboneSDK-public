"""Pipeline — builds a text summary dict from raw input."""

from src import tokenizer


def summarize(text: str) -> dict:
    """Return {"words": int, "chars": int} for the input text.

    "chars" counts non-space characters.

    BUG: uses len(text) for chars instead of len(text.replace(' ', '')),
    so spaces are counted as characters.
    """
    return {
        "words": tokenizer.count_words(text),
        "chars": len(text),
    }
