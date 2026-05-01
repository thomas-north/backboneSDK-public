"""Tests for Tracker and threshold.is_breached.

Both src/tracker.py and src/threshold.py contain bugs.
All three tests fail in the before state.
Fixing only tracker.py:    test_threshold_* still fail (is_breached uses wrong operator).
Fixing only threshold.py:  test_delta_* still fail (delta subtracts wrong direction).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.tracker import Tracker
from src.threshold import is_breached


def test_delta_positive_change():
    """delta(old=10, new=30) must be +20 (new - old), not -20."""
    t = Tracker()
    assert t.delta(10, 30) == 20


def test_threshold_breached():
    """is_breached(100, limit=90) must be True — value exceeds limit."""
    assert is_breached(100, 90) is True


def test_threshold_not_breached():
    """is_breached(50, limit=90) must be False — value is below limit."""
    assert is_breached(50, 90) is False
