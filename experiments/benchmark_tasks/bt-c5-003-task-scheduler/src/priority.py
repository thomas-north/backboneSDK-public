"""Priority — ranks tasks by their priority value."""


def rank(tasks: list) -> list:
    """Return tasks sorted by priority descending (highest priority first).

    BUG: sorts by 'due' descending instead of 'priority' descending.
    """
    return sorted(tasks, key=lambda t: t["due"], reverse=True)
