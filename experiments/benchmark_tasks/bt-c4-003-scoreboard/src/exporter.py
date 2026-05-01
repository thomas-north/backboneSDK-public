"""Exporter — serialises leaderboard data to CSV text. (No bugs here.)"""


def to_csv(ranking: list) -> str:
    lines = ["name,score"]
    for name, score in ranking:
        lines.append(f"{name},{score}")
    return "\n".join(lines)
