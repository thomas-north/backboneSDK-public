from __future__ import annotations


def relative_to(path: str, base: str) -> str:
    if not path.startswith(base):
        return path
    return base
