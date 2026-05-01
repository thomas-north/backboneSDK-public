"""Report generation — needs refactor to extract duplicated header logic."""


def render_user_report(username: str, score: int) -> str:
    # Duplicated header construction — extract to _make_header()
    header = f"=== Report for {username} ==="
    separator = "=" * len(header)
    return f"{separator}\n{header}\n{separator}\nScore: {score}"


def render_admin_report(username: str, role: str) -> str:
    # Same duplicated header construction
    header = f"=== Report for {username} ==="
    separator = "=" * len(header)
    return f"{separator}\n{header}\n{separator}\nRole: {role}"
