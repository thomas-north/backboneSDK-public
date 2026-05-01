"""Storage — serialises and restores a task list. (No bugs here.)"""
import json


def dump(tasks: list) -> str:
    return json.dumps(tasks)


def load(data: str) -> list:
    return json.loads(data)
