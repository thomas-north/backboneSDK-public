from __future__ import annotations

from pathlib import Path

from backbonesdk.core.tools.base import ToolError, ToolResult


def _assert_within_root(path: Path, repo_root: Path) -> None:
    """Raise ToolError if `path` does not resolve to within `repo_root`."""
    try:
        path.resolve().relative_to(repo_root.resolve())
    except ValueError:
        raise ToolError(
            f"Path {path!r} is outside repo root {repo_root!r}"
        )


def read_file(path: Path, repo_root: Path) -> ToolResult:
    """Read a file that must reside within repo_root."""
    _assert_within_root(path, repo_root)
    try:
        content = path.read_text(encoding="utf-8")
        return ToolResult(output=content)
    except FileNotFoundError:
        raise ToolError(f"File not found: {path}")
    except PermissionError:
        raise ToolError(f"Permission denied: {path}")
    except Exception as exc:
        raise ToolError(f"Cannot read {path}: {exc}") from exc


def write_file(path: Path, content: str, repo_root: Path) -> ToolResult:
    """Write content to a file that must reside within repo_root."""
    _assert_within_root(path, repo_root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return ToolResult(output=f"Written: {path}")
    except PermissionError:
        raise ToolError(f"Permission denied: {path}")
    except Exception as exc:
        raise ToolError(f"Cannot write {path}: {exc}") from exc


def list_directory(root: Path, repo_root: Path, pattern: str = "*") -> ToolResult:
    """List files under `root` matching `pattern`. `root` must be within repo_root."""
    _assert_within_root(root, repo_root)
    if not root.exists():
        raise ToolError(f"Directory not found: {root}")
    try:
        matches = [
            str(p.relative_to(root))
            for p in root.rglob(pattern)
            if p.is_file()
        ]
        return ToolResult(output="\n".join(sorted(matches)))
    except Exception as exc:
        raise ToolError(f"Cannot list {root}: {exc}") from exc
