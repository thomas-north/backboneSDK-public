"""Logger — records inventory events in memory. (No bugs here.)"""


class EventLogger:
    def __init__(self):
        self._events = []

    def log(self, action: str, name: str, qty: int) -> None:
        self._events.append({"action": action, "item": name, "qty": qty})

    def history(self) -> list:
        return list(self._events)
