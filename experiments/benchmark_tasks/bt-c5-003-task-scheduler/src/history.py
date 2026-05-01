"""History — records completed task events. (No bugs here.)"""


class TaskHistory:
    def __init__(self):
        self._completed = []

    def mark_done(self, name: str) -> None:
        self._completed.append(name)

    def completed(self) -> list:
        return list(self._completed)

    def count(self) -> int:
        return len(self._completed)
