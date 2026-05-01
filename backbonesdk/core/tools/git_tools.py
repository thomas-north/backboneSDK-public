from __future__ import annotations

from pathlib import Path

from backbonesdk.core.tools.base import ToolError, ToolResult
from backbonesdk.core.tools.shell_tools import ShellTool
from backbonesdk.core.validators.policy_checks import DEFAULT_POLICY


def git_diff(repo_root: Path, extra_args: str = "") -> ToolResult:
    """Return the current git diff for the repo.

    `extra_args` may be e.g. ``"HEAD"`` or ``"-- path/to/file"``.
    Raises ToolError if git is unavailable or the repo is invalid.
    """
    command = f"git diff {extra_args}".strip()
    tool = ShellTool(repo_root=repo_root, policy=DEFAULT_POLICY)
    return tool.run(command, cwd=repo_root)


def git_status(repo_root: Path) -> ToolResult:
    """Return the current git status for the repo."""
    tool = ShellTool(repo_root=repo_root, policy=DEFAULT_POLICY)
    return tool.run("git status", cwd=repo_root)
