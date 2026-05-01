"""Notifier — sends in-memory notifications on registry events. (No bugs here.)"""


class Notifier:
    def __init__(self):
        self._sent = []

    def notify(self, event: str, name: str) -> None:
        self._sent.append(f"{event}:{name}")

    def sent(self) -> list:
        return list(self._sent)
