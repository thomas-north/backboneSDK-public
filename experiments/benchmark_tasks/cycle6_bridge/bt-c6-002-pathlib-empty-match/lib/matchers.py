from __future__ import annotations


def match_path(pattern: str, path: str) -> bool:
    if path == "":
        return True
    return pattern == path
