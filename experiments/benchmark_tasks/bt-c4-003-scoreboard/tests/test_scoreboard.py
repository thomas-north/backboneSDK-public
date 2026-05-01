"""Tests for scorer and leaderboard.

Both src/scorer.py and src/leaderboard.py contain bugs.
All three tests fail in the before state.
Fixing only scorer.py:     test_top_n_order still fails (leaderboard sorts ascending).
Fixing only leaderboard.py: test_average still fails (scorer adds +1).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.scorer import average
from src.leaderboard import top_n


def test_average():
    """average([4, 6]) must be 5.0, not 6.0."""
    assert average([4, 6]) == 5.0


def test_top_n_order():
    """top_n must return highest scorers first (descending)."""
    result = top_n({"alice": 80, "bob": 95, "carol": 60}, 2)
    assert result == [("bob", 95), ("alice", 80)]


def test_top_1():
    """top_n with n=1 must return the single highest scorer."""
    result = top_n({"x": 10, "y": 20}, 1)
    assert result == [("y", 20)]
