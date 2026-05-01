"""Scheduler — manages a queue of tasks and answers timing queries."""


class Scheduler:
    def __init__(self):
        self.tasks = []

    def add(self, name: str, due: int, priority: int) -> None:
        """Add a task with a due timestamp and a priority value."""
        self.tasks.append({"name": name, "due": due, "priority": priority})

    def next_due(self) -> dict | None:
        """Return the task with the smallest (soonest) due value.

        BUG: returns the task with the largest (latest) due value instead.
        """
        if not self.tasks:
            return None
        return max(self.tasks, key=lambda t: t["due"])

    def all_tasks(self) -> list:
        """Return all tasks. (No bugs here.)"""
        return list(self.tasks)
