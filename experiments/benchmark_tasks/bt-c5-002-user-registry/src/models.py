"""Models — data classes for registry entities. (No bugs here.)"""

from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool

    def to_record(self) -> dict:
        return {"name": self.name, "active": self.active}
