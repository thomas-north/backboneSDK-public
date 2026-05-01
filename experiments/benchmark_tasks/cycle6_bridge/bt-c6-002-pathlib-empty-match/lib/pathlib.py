from __future__ import annotations

from .matchers import match_path
from .paths import normalize_path
from .utils import empty_path


def path_matches(pattern: str, path: str) -> bool:
    target = normalize_path(path)
    return match_path(pattern, target)
