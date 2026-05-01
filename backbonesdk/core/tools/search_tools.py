from __future__ import annotations

import re
from pathlib import Path

from backbonesdk.core.tools.base import ToolError, ToolResult
from backbonesdk.core.tools.file_tools import _assert_within_root


def grep_files(
    root: Path,
    repo_root: Path,
    pattern: str,
    glob: str = "**/*",
    context_lines: int = 0,
) -> ToolResult:
    """Search for `pattern` (regex) in files under `root` matching `glob`.

    `root` must be within repo_root. Returns matching lines as path:lineno:line.
    """
    _assert_within_root(root, repo_root)

    try:
        regex = re.compile(pattern)
    except re.error as exc:
        raise ToolError(f"Invalid regex pattern {pattern!r}: {exc}") from exc

    lines: list[str] = []
    try:
        candidates = [p for p in root.glob(glob) if p.is_file()]
    except Exception as exc:
        raise ToolError(f"Cannot search {root}: {exc}") from exc

    for file_path in sorted(candidates):
        try:
            file_lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue

        for i, line in enumerate(file_lines, start=1):
            if regex.search(line):
                rel = file_path.relative_to(root)
                if context_lines:
                    start = max(0, i - 1 - context_lines)
                    end = min(len(file_lines), i + context_lines)
                    for j in range(start, end):
                        prefix = ">" if j == i - 1 else " "
                        lines.append(f"{rel}:{j + 1}{prefix} {file_lines[j]}")
                else:
                    lines.append(f"{rel}:{i}: {line}")

    return ToolResult(output="\n".join(lines))
