"""Renderer — formats report rows as human-readable strings."""


def render_row(label: str, value) -> str:
    """Return a formatted 'label: value' string.

    BUG: swaps label and value — returns 'value: label' instead.
    """
    return f"{value}: {label}"


def render_header(title: str) -> str:
    """Return a formatted header line. (No bugs here.)"""
    return f"=== {title} ==="
