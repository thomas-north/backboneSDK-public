"""Formatter — renders pipeline output as a readable string. (No bugs here.)"""


def format_summary(summary: dict) -> str:
    return f"Words: {summary['words']}, Characters: {summary['chars']}"
