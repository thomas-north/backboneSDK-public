from __future__ import annotations

import json
import shlex
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from backbonesdk.core.tools.base import ToolError, ToolResult
from backbonesdk.core.validators.policy_checks import (
    CommandPolicy,
    PolicyAction,
    check_command,
    DEFAULT_POLICY,
)

# Shell metacharacters that indicate chaining or injection attempts.
# Any command string containing one of these is rejected before policy evaluation.
_SHELL_METACHARACTERS = (";", "&&", "||", "|", ">", "<", "`", "$(", "\n")


class ShellTool:
    """Controlled shell execution with policy enforcement and command logging.

    Safety model:
    - Shell metacharacters in the command string are rejected outright.
    - The normalised command (shlex-parsed, space-rejoined) is checked against policy.
    - Execution uses shell=False with an argv list — the shell is never invoked.
    - cwd must resolve to within repo_root.
    - Every call (allowed or denied) is appended to the JSONL command log.
    """

    def __init__(
        self,
        repo_root: Path,
        policy: CommandPolicy | None = None,
        log_path: Path | None = None,
    ) -> None:
        self._repo_root = repo_root.resolve()
        self._policy = policy if policy is not None else DEFAULT_POLICY
        # Default log is anchored to repo_root, not the process cwd.
        self._log_path = (
            log_path if log_path is not None
            else self._repo_root / "logs" / "shell_commands.jsonl"
        )

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def run(self, command: str, cwd: Path | None = None) -> ToolResult:
        """Run an approved command inside the repo root.

        Raises ToolError if:
        - the command contains shell metacharacters
        - policy denies or requires approval for the command
        - cwd resolves outside repo_root
        """
        if self._has_metacharacters(command):
            self._log(command, cwd, exit_code=-1, denied=True)
            raise ToolError(
                f"Command contains shell metacharacter — "
                f"chaining and redirection are not permitted: {command!r}"
            )

        try:
            argv = shlex.split(command)
        except ValueError as exc:
            raise ToolError(f"Cannot parse command {command!r}: {exc}") from exc

        if not argv:
            raise ToolError("Empty command.")

        # Policy matching uses the normalised joined form so existing patterns work.
        normalised = " ".join(argv)
        action = check_command(self._policy, normalised)

        if action == PolicyAction.deny:
            self._log(command, cwd, exit_code=-1, denied=True)
            raise ToolError(f"Command denied by policy: {command!r}")
        if action == PolicyAction.ask:
            # In Milestone 1A, 'ask' is treated as denied at execution time.
            self._log(command, cwd, exit_code=-1, denied=True)
            raise ToolError(f"Command requires approval (ask): {command!r}")

        effective_cwd = self._resolve_cwd(cwd)

        try:
            result = subprocess.run(
                argv,            # list form — shell is never invoked
                shell=False,
                cwd=effective_cwd,
                capture_output=True,
                text=True,
            )
        except FileNotFoundError as exc:
            self._log(command, effective_cwd, exit_code=-1, denied=False)
            raise ToolError(f"Executable not found: {argv[0]!r}") from exc
        except Exception as exc:
            self._log(command, effective_cwd, exit_code=-1, denied=False)
            raise ToolError(f"Shell execution failed: {exc}") from exc

        self._log(command, effective_cwd, exit_code=result.returncode, denied=False)
        return ToolResult(
            output=result.stdout,
            exit_code=result.returncode,
            error=result.stderr,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _has_metacharacters(command: str) -> bool:
        return any(meta in command for meta in _SHELL_METACHARACTERS)

    def _resolve_cwd(self, cwd: Path | None) -> Path:
        resolved = (cwd or self._repo_root).resolve()
        try:
            resolved.relative_to(self._repo_root)
        except ValueError:
            raise ToolError(
                f"cwd {resolved!r} is outside repo root {self._repo_root!r}"
            )
        return resolved

    def _log(
        self, command: str, cwd: Path | None, exit_code: int, denied: bool
    ) -> None:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "command": command,
            "cwd": str(cwd) if cwd else str(self._repo_root),
            "exit_code": exit_code,
            "denied": denied,
        }
        try:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with self._log_path.open("a") as fh:
                fh.write(json.dumps(entry) + "\n")
        except Exception:
            pass  # logging must never crash the caller
