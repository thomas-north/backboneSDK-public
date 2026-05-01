"""HTTP client stub using application config."""

from src.config import get_timeout, get_retries


def make_request(url: str) -> dict:
    """Return a request configuration dict for the given URL.

    Keys: url (str), timeout (int, seconds), retries (int).
    """
    return {
        "url": url,
        "timeout": get_timeout() * 1000,  # bug: should not multiply; timeout is already in seconds
        "retries": get_retries(),
    }
