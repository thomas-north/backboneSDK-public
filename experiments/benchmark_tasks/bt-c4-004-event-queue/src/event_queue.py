"""EventQueue — a simple FIFO queue for event dicts."""


class EventQueue:
    def __init__(self):
        self._events = []

    def push(self, event: dict) -> None:
        """Enqueue an event."""
        self._events.append(event)

    def pop(self) -> dict | None:
        """Dequeue the oldest event (FIFO).

        BUG: pops from the end (LIFO) instead of the front.
        """
        if not self._events:
            return None
        return self._events.pop()

    def size(self) -> int:
        return len(self._events)
