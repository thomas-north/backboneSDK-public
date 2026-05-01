import subprocess

import pytest

from backbonesdk.core.tools.git_tools import git_diff, git_status


@pytest.fixture()
def git_repo(tmp_path):
    """Create a minimal git repo with one commit."""
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=tmp_path, check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test"],
        cwd=tmp_path, check=True, capture_output=True,
    )
    (tmp_path / "README.md").write_text("# test repo\n")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "init"],
        cwd=tmp_path, check=True, capture_output=True,
    )
    return tmp_path


def test_git_status_clean_repo(git_repo):
    result = git_status(git_repo)
    assert result.ok
    assert "nothing to commit" in result.output or "working tree clean" in result.output


def test_git_status_with_untracked_file(git_repo):
    (git_repo / "new_file.py").write_text("x = 1\n")
    result = git_status(git_repo)
    assert result.ok
    assert "new_file.py" in result.output


def test_git_diff_clean_repo(git_repo):
    result = git_diff(git_repo)
    assert result.ok
    assert result.output.strip() == ""


def test_git_diff_with_modification(git_repo):
    (git_repo / "README.md").write_text("# modified\n")
    result = git_diff(git_repo)
    assert result.ok
    assert "modified" in result.output


def test_git_diff_with_extra_args(git_repo):
    result = git_diff(git_repo, extra_args="HEAD")
    assert result.ok


# --- injection via extra_args is caught by ShellTool metachar check ---

def test_git_diff_injection_via_extra_args_rejected(git_repo):
    from backbonesdk.core.tools.base import ToolError
    with pytest.raises(ToolError, match="metacharacter"):
        git_diff(git_repo, extra_args="HEAD && rm -rf /")


def test_git_diff_semicolon_injection_rejected(git_repo):
    from backbonesdk.core.tools.base import ToolError
    with pytest.raises(ToolError, match="metacharacter"):
        git_diff(git_repo, extra_args="HEAD; cat /etc/passwd")
