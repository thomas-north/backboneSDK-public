# Task: add a module-level docstring summarising this module's purpose and API.
# The agent should read the code below and produce a concise docstring.
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


@dataclass
class Stage:
    name: str
    fn: Callable[[dict], dict]


@dataclass
class Pipeline:
    stages: list[Stage] = field(default_factory=list)

    def add_stage(self, stage: Stage) -> None:
        self.stages.append(stage)

    def run(self, data: dict) -> dict:
        for stage in self.stages:
            data = stage.fn(data)
        return data
