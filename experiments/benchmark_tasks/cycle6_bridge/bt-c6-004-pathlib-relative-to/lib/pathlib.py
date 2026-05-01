from __future__ import annotations

from .relative import relative_to
from .normalize import normalize_path


def relpath(path: str, base: str) -> str:
    return relative_to(normalize_path(path), normalize_path(base))
