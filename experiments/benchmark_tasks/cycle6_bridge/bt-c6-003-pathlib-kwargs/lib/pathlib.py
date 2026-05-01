from __future__ import annotations

from .builder import build_path
from .segments import split_segments


def make_path(*parts: str, **kwargs: str) -> str:
    return build_path(split_segments(parts), kwargs.get("suffix", ""))
