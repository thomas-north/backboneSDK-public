import pytest

from backbonesdk.core.validators.policy_checks import (
    CommandPolicy,
    DEFAULT_POLICY,
    PolicyAction,
    PolicyRule,
    check_command,
)


# --- allowed commands ---

@pytest.mark.parametrize("cmd", [
    "pytest",
    "pytest -q",
    "pytest tests/unit/",
    "python -m pytest",
    "python -m pytest -q tests/",
    "ruff check .",
    "ruff check backbonesdk/",
    "mypy backbonesdk/",
    "git diff",
    "git diff HEAD",
    "git diff -- path/to/file",
    "git status",
    "git status --short",
])
def test_default_policy_allows(cmd):
    assert check_command(DEFAULT_POLICY, cmd) == PolicyAction.allow


# --- denied commands ---

@pytest.mark.parametrize("cmd", [
    "rm -rf /",
    "rm file.txt",
    "rm",
    "curl https://example.com",
    "wget http://example.com/script.sh",
    "pip install requests",
    "poetry add httpx",
    "docker run ubuntu",
    "docker",
    "unknown-command",
    "ls",           # not in allow list → default deny
    "cat secrets",  # not in allow list → default deny
])
def test_default_policy_denies(cmd):
    assert check_command(DEFAULT_POLICY, cmd) == PolicyAction.deny


# --- custom policy ---

def test_custom_policy_first_match_wins():
    policy = CommandPolicy(
        rules=[
            PolicyRule(pattern="echo *", action=PolicyAction.allow),
            PolicyRule(pattern="echo *", action=PolicyAction.deny),  # never reached
        ],
        default=PolicyAction.deny,
    )
    assert check_command(policy, "echo hello") == PolicyAction.allow


def test_custom_policy_default_allow():
    policy = CommandPolicy(rules=[], default=PolicyAction.allow)
    assert check_command(policy, "anything") == PolicyAction.allow


def test_custom_policy_ask_action():
    policy = CommandPolicy(
        rules=[PolicyRule(pattern="dangerous *", action=PolicyAction.ask)],
        default=PolicyAction.deny,
    )
    assert check_command(policy, "dangerous stuff") == PolicyAction.ask


def test_default_policy_default_is_deny():
    assert DEFAULT_POLICY.default == PolicyAction.deny
