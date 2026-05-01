"""Tests for aggregator and renderer.

Both src/aggregator.py and src/renderer.py contain bugs.
All three tests fail in the before state.
Fixing only aggregator.py: test_render_row still fails (renderer swaps label/value).
Fixing only renderer.py:   test_mean still fails (aggregator returns sum not mean).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.aggregator import mean
from src.renderer import render_row


def test_mean():
    """mean([4, 6, 8]) must be 6.0, not 18.0."""
    assert mean([4, 6, 8]) == 6.0


def test_render_row():
    """render_row must produce 'label: value', not 'value: label'."""
    assert render_row("Revenue", 1000) == "Revenue: 1000"


def test_combined():
    """Both mean and render_row must be correct for this test to pass."""
    val = mean([10, 20])
    row = render_row("Avg", val)
    assert row == "Avg: 15.0"
