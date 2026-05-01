"""Serializer — converts user records to portable dicts."""


def to_dict(user: dict) -> dict:
    """Return a serializable dict for user.

    BUG: omits the 'active' field from the output.
    """
    return {"name": user["name"]}


def from_dict(data: dict) -> dict:
    """Reconstruct a user record from a dict. (No bugs here.)"""
    return {"name": data["name"], "active": data.get("active", False)}
