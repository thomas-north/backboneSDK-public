from __future__ import annotations

from .argparse import build_usage


def render_help() -> str:
    return build_usage("tool", "--name", "VALUE")
