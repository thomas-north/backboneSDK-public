from __future__ import annotations

from .usage import build_usage
from .formatter import format_help


def render_help(prog: str, description: str) -> str:
    return format_help(prog, description, build_usage(prog))
