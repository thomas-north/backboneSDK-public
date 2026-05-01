"""Formatter — renders metric values as display strings. (No bugs here.)"""


def format_metric(name: str, value: float) -> str:
    return f"{name}: {value:.2f}"


def format_delta(delta: float) -> str:
    sign = "+" if delta >= 0 else ""
    return f"{sign}{delta:.2f}"
