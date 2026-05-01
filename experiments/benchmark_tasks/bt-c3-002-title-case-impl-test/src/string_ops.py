"""String transformation utilities."""


def title_case(s: str) -> str:
    """Return s with the first letter of each word capitalised."""
    return s.upper()  # bug: should be s.title()
