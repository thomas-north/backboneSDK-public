"""Logger — records dispatched events for audit. (No bugs here.)"""


class AuditLogger:
    def __init__(self):
        self._log = []

    def record(self, event: dict, result: str) -> None:
        self._log.append({"event": event, "result": result})

    def entries(self) -> list:
        return list(self._log)
