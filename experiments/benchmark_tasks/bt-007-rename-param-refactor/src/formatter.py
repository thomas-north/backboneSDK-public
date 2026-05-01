"""Text formatter — parameter name `s` should be renamed to `text`."""


def truncate(s: str, max_len: int = 80) -> str:
    """Return s truncated to max_len characters with ellipsis."""
    if len(s) <= max_len:
        return s
    return s[:max_len - 1] + "…"


def pad_right(s: str, width: int, char: str = " ") -> str:
    """Return s right-padded to width using char."""
    return s.ljust(width, char)
