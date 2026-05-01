"""Tests for tokenizer and pipeline.

Both src/tokenizer.py and src/pipeline.py contain bugs.
All three tests fail in the before state.
Fixing only tokenizer.py: test_char_count still fails (pipeline uses len(text) for chars).
Fixing only pipeline.py:  test_word_count still fails (tokenizer returns len(text)).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src import tokenizer
from src.pipeline import summarize


def test_word_count():
    """count_words('hello world') must return 2, not 11."""
    assert tokenizer.count_words("hello world") == 2


def test_char_count():
    """summarize chars must count non-space chars: 'hello world' has 10."""
    result = summarize("hello world")
    assert result["chars"] == 10


def test_both_fields():
    """Both fields correct for a three-word string."""
    result = summarize("foo bar baz")
    assert result["words"] == 3
    assert result["chars"] == 9
