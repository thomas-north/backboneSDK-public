"""Validator — checks user record fields before insert. (No bugs here.)"""


def is_valid(user: dict) -> bool:
    return (
        isinstance(user.get("name"), str)
        and len(user["name"]) > 0
        and isinstance(user.get("active"), bool)
    )
