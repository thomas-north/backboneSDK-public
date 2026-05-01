"""Exporter — writes metric snapshots to a CSV string. (No bugs here.)"""


def to_csv(snapshots: list) -> str:
    lines = ["name,value,timestamp"]
    for s in snapshots:
        lines.append(f"{s['name']},{s['value']},{s.get('timestamp', '')}")
    return "\n".join(lines)
