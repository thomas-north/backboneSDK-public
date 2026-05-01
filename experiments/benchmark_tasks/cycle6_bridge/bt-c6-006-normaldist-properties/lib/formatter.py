from __future__ import annotations


def format_values(values: list[float]) -> str:
    return ",".join(str(v) for v in values)
