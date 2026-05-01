"""Logger — records registry operations in memory. (No bugs here.)"""


class RegistryLogger:
    def __init__(self):
        self._log = []

    def record(self, action: str, name: str) -> None:
        self._log.append({"action": action, "name": name})

    def entries(self) -> list:
        return list(self._log)
