from __future__ import annotations


def format_usage(prog: str, option: str, metavar: str) -> str:
    return f"usage: {prog} {option} {metavar}"
