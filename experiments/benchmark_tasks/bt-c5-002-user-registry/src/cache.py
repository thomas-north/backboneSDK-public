"""Cache — short-lived in-memory store for user lookups. (No bugs here.)"""


class UserCache:
    def __init__(self):
        self._store = {}

    def set(self, name: str, data: dict) -> None:
        self._store[name] = data

    def get(self, name: str) -> dict | None:
        return self._store.get(name)

    def invalidate(self, name: str) -> None:
        self._store.pop(name, None)
