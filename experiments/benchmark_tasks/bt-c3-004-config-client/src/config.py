"""Application configuration defaults."""


def get_timeout() -> int:
    """Return the default request timeout in seconds."""
    return None  # bug: should return 30


def get_retries() -> int:
    """Return the default maximum retry count."""
    raise NotImplementedError  # not yet implemented; should return 3
