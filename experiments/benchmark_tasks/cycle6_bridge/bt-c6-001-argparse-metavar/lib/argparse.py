from __future__ import annotations

from .formatter import format_usage
from .metavar import format_metavar
from .parsing import parse_option


def build_usage(prog: str, option: str, metavar: str) -> str:
    parsed = parse_option(option)
    return format_usage(prog, parsed, format_metavar(metavar))
