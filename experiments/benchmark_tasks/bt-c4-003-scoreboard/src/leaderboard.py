"""Leaderboard — ranks players by score."""


def top_n(scores_dict: dict, n: int) -> list:
    """Return the top-n (name, score) pairs in descending order.

    BUG: sorts ascending instead of descending.
    """
    ranked = sorted(scores_dict.items(), key=lambda kv: kv[1])
    return ranked[:n]
