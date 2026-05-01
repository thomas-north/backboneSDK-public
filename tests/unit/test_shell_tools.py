import json
import sys

import pytest

from backbonesdk.core.tools.base import ToolError
from backbonesdk.core.tools.shell_tools import ShellTool
from backbonesdk.core.validators.policy_checks import (
    CommandPolicy,
    PolicyAction,
    PolicyRule,
)


def allow_all_policy():
    return CommandPolicy(rules=[], default=PolicyAction.allow)


def deny_all_policy():
    return CommandPolicy(rules=[], default=PolicyAction.deny)


# --- policy enforcement ---

def test_denied_command_raises(tmp_path):
    tool = ShellTool(repo_root=tmp_path, policy=deny_all_policy())
    with pytest.raises(ToolError, match="denied by policy"):
        tool.run("echo hello")


def test_allowed_command_runs(tmp_path):
    tool = ShellTool(repo_root=tmp_path, policy=allow_all_policy())
    result = tool.run("echo hello")
    assert result.ok
    assert "hello" in result.output


def test_ask_command_raises(tmp_path):
    policy = CommandPolicy(
        rules=[PolicyRule(pattern="echo *", action=PolicyAction.ask)],
        default=PolicyAction.deny,
    )
    tool = ShellTool(repo_root=tmp_path, policy=policy)
    with pytest.raises(ToolError, match="requires approval"):
        tool.run("echo hello")


# --- shell metacharacter / injection rejection ---

@pytest.mark.parametrize("cmd", [
    "echo hello; rm -rf /",
    "echo hello && rm -rf /",
    "echo hello || rm -rf /",
    "echo hello | cat",
    "echo hello > /tmp/out",
    "echo hello < /dev/null",
    "echo `whoami`",
    "echo $(whoami)",
    "echo hello\nrm -rf /",
])
def test_metacharacter_rejected(tmp_path, cmd):
    tool = ShellTool(repo_root=tmp_path, policy=allow_all_policy())
    with pytest.raises(ToolError, match="metacharacter"):
        tool.run(cmd)


def test_allowed_prefix_with_chaining_is_rejected(tmp_path):
    """pytest -q; rm -rf / must be denied even though 'pytest *' is in the allow list."""
    from backbonesdk.core.validators.policy_checks import DEFAULT_POLICY
    tool = ShellTool(repo_root=tmp_path, policy=DEFAULT_POLICY)
    with pytest.raises(ToolError, match="metacharacter"):
        tool.run("pytest -q; rm -rf /")


# --- cwd enforcement ---

def test_cwd_inside_repo_root_allowed(tmp_path):
    sub = tmp_path / "sub"
    sub.mkdir()
    tool = ShellTool(repo_root=tmp_path, policy=allow_all_policy())
    result = tool.run("echo ok", cwd=sub)
    assert result.ok


def test_cwd_outside_repo_root_raises(tmp_path):
    other = tmp_path.parent
    tool = ShellTool(repo_root=tmp_path, policy=allow_all_policy())
    with pytest.raises(ToolError, match="outside repo root"):
        tool.run("echo hi", cwd=other)


# --- command logging ---

def test_metacharacter_rejected_command_is_logged(tmp_path):
    """Metacharacter-rejected commands must appear in the audit log as denied."""
    log_path = tmp_path / "logs" / "cmds.jsonl"
    tool = ShellTool(repo_root=tmp_path, policy=allow_all_policy(), log_path=log_path)
    with pytest.raises(ToolError, match="metacharacter"):
        tool.run("echo hello; rm -rf /")
    assert log_path.exists()
    entry = json.loads(log_path.read_text().strip())
    assert entry["denied"] is True
    assert "echo hello; rm -rf /" in entry["command"]
    assert entry["exit_code"] == -1


def test_denied_command_is_logged(tmp_path):
    log_path = tmp_path / "logs" / "cmds.jsonl"
    tool = ShellTool(repo_root=tmp_path, policy=deny_all_policy(), log_path=log_path)
    with pytest.raises(ToolError):
        tool.run("echo rm")
    assert log_path.exists()
    entry = json.loads(log_path.read_text().strip())
    assert entry["denied"] is True
    assert entry["command"] == "echo rm"


def test_allowed_command_is_logged(tmp_path):
    log_path = tmp_path / "logs" / "cmds.jsonl"
    tool = ShellTool(repo_root=tmp_path, policy=allow_all_policy(), log_path=log_path)
    tool.run("echo logged")
    entry = json.loads(log_path.read_text().strip())
    assert entry["denied"] is False
    assert entry["command"] == "echo logged"
    assert "ts" in entry
    assert "exit_code" in entry


def test_multiple_commands_append_log(tmp_path):
    log_path = tmp_path / "logs" / "cmds.jsonl"
    tool = ShellTool(repo_root=tmp_path, policy=allow_all_policy(), log_path=log_path)
    tool.run("echo first")
    tool.run("echo second")
    lines = log_path.read_text().strip().splitlines()
    assert len(lines) == 2


# --- default log path anchored to repo_root ---

def test_default_log_path_is_under_repo_root(tmp_path):
    tool = ShellTool(repo_root=tmp_path, policy=allow_all_policy())
    tool.run("echo hi")
    log = tmp_path / "logs" / "shell_commands.jsonl"
    assert log.exists(), f"Expected default log at {log}"
    entry = json.loads(log.read_text().strip())
    assert entry["command"] == "echo hi"


# --- exit code propagation ---

def test_nonzero_exit_code_propagated(tmp_path):
    # Write a small script so we avoid embedding metacharacters in the command string.
    script = tmp_path / "_exit2.py"
    script.write_text("raise SystemExit(2)\n")
    tool = ShellTool(repo_root=tmp_path, policy=allow_all_policy())
    result = tool.run(f"{sys.executable} {script}")
    assert result.exit_code == 2
    assert not result.ok
