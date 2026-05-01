"""Tests for Registry and Serializer.

Both src/registry.py and src/serializer.py contain bugs.
All three tests fail in the before state.
Fixing only registry.py:    test_serializer_* still fail (active field still missing).
Fixing only serializer.py:  test_count_active still fails (counts all users).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.registry import Registry
from src.serializer import to_dict


def test_count_active():
    """count_active must count only active=True users."""
    r = Registry()
    r.add("alice", True)
    r.add("bob", False)
    r.add("carol", True)
    assert r.count_active() == 2


def test_serializer_includes_active_true():
    """to_dict must include the 'active' field."""
    d = to_dict({"name": "alice", "active": True})
    assert d == {"name": "alice", "active": True}


def test_serializer_includes_active_false():
    """to_dict must preserve active=False, not silently drop it."""
    d = to_dict({"name": "bob", "active": False})
    assert "active" in d and d["active"] is False
