"""Tests for Store and Inventory.

Both src/inventory.py and src/store.py contain bugs.
All three tests fail in the before state.
Fixing only inventory.py: test_get_empty still fails (store.get_stock returns -1).
Fixing only store.py:     test_restock_positive still fails (add_item subtracts).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.store import Store


def test_restock_positive():
    """After restocking 10 units, stock level must be 10 (not -10)."""
    store = Store()
    store.restock("apple", 10)
    assert store.get_stock("apple") == 10


def test_restock_accumulates():
    """Two restocks should sum (not subtract twice)."""
    store = Store()
    store.restock("banana", 5)
    store.restock("banana", 3)
    assert store.get_stock("banana") == 8


def test_get_empty():
    """Stock level for an unknown item must be 0, not -1."""
    store = Store()
    assert store.get_stock("unknown_item") == 0
