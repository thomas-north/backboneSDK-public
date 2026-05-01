"""Tests for Scheduler and priority.rank.

Both src/scheduler.py and src/priority.py contain bugs.
All three tests fail in the before state.
Fixing only scheduler.py: test_rank_by_priority still fails (rank sorts by due).
Fixing only priority.py:  test_next_due still fails (scheduler returns latest not soonest).
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from src.scheduler import Scheduler
from src.priority import rank


def test_next_due_returns_soonest():
    """next_due must return the task with the smallest due value."""
    s = Scheduler()
    s.add("early", due=1, priority=2)
    s.add("late", due=100, priority=5)
    assert s.next_due()["name"] == "early"


def test_rank_by_priority():
    """rank must order tasks by priority descending, not by due."""
    tasks = [
        {"name": "urgent", "due": 100, "priority": 9},
        {"name": "low_pri", "due": 50, "priority": 1},
        {"name": "medium", "due": 20, "priority": 5},
    ]
    ranked = rank(tasks)
    # By priority desc: urgent(9), medium(5), low_pri(1) → ranked[1] == "medium"
    # By due desc:      urgent(100), low_pri(50), medium(20) → ranked[1] == "low_pri"
    assert ranked[0]["name"] == "urgent"
    assert ranked[1]["name"] == "medium"


def test_rank_two_tasks():
    """rank must put the higher-priority task first."""
    tasks = [
        {"name": "low", "due": 5, "priority": 1},
        {"name": "high", "due": 1, "priority": 9},
    ]
    ranked = rank(tasks)
    assert ranked[0]["name"] == "high"
