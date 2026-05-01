"""Models — data classes for scheduler entities. (No bugs here.)"""

from dataclasses import dataclass


@dataclass
class Task:
    name: str
    due: int
    priority: int

    def to_record(self) -> dict:
        return {"name": self.name, "due": self.due, "priority": self.priority}
