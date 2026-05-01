"""Notifier — sends in-memory alerts when tasks are due. (No bugs here.)"""


class DueNotifier:
    def __init__(self):
        self._alerts = []

    def alert(self, task_name: str) -> None:
        self._alerts.append(task_name)

    def pending(self) -> list:
        return list(self._alerts)
