"""Metrics — counts events processed per kind. (No bugs here.)"""


class EventCounter:
    def __init__(self):
        self._counts = {}

    def increment(self, kind: str) -> None:
        self._counts[kind] = self._counts.get(kind, 0) + 1

    def count(self, kind: str) -> int:
        return self._counts.get(kind, 0)

    def totals(self) -> dict:
        return dict(self._counts)
