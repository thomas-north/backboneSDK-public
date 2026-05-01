"""Models — data classes for scoreboard entities. (No bugs here.)"""

from dataclasses import dataclass


@dataclass
class PlayerRecord:
    name: str
    score: float

    def __repr__(self) -> str:
        return f"PlayerRecord({self.name!r}, {self.score})"
