"""Tests for EventQueue and Dispatcher.

Both src/event_queue.py and src/dispatcher.py contain bugs.
All three tests fail in the before state.
Fixing only event_queue.py: test_dispatch_alert still fails (dispatcher checks wrong key).
Fixing only dispatcher.py:  test_fifo_order still fails (queue pops from wrong end).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.event_queue import EventQueue
from src.dispatcher import Dispatcher


def test_fifo_order():
    """Events must be dequeued in the order they were enqueued (FIFO)."""
    q = EventQueue()
    q.push({"id": 1})
    q.push({"id": 2})
    first = q.pop()
    assert first["id"] == 1, f"Expected id=1 (FIFO), got id={first['id']}"


def test_dispatch_alert():
    """Dispatcher must detect kind='alert' and return 'ALERT: ...'"""
    d = Dispatcher()
    result = d.dispatch({"kind": "alert", "msg": "urgent"})
    assert result == "ALERT: urgent", f"Got: {result!r}"


def test_dispatch_info():
    """Dispatcher must return 'INFO: ...' for non-alert events."""
    d = Dispatcher()
    result = d.dispatch({"kind": "info", "msg": "ok"})
    assert result == "INFO: ok", f"Got: {result!r}"
