"""Registry — stores and queries user records."""


class Registry:
    def __init__(self):
        self.users = []

    def add(self, name: str, active: bool) -> None:
        self.users.append({"name": name, "active": active})

    def count_active(self) -> int:
        """Return the number of active users.

        BUG: counts all users regardless of active flag.
        """
        return len(self.users)

    def all_names(self) -> list:
        """Return all user names. (No bugs here.)"""
        return [u["name"] for u in self.users]
