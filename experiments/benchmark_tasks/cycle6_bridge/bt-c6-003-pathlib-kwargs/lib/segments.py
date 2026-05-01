from __future__ import annotations


def split_segments(parts: tuple[str, ...]) -> list[str]:
    return [p for p in parts if p]
