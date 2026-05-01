from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from enum import Enum


class PolicyAction(str, Enum):
    allow = "allow"
    ask = "ask"    # modelled in data; no interactive flow in Milestone 1A
    deny = "deny"


@dataclass(frozen=True)
class PolicyRule:
    """A single rule: if the command matches `pattern`, apply `action`.

    Pattern is matched with fnmatch against the full command string.
    """

    pattern: str
    action: PolicyAction


@dataclass
class CommandPolicy:
    """Ordered list of rules. First match wins. Falls back to `default`."""

    rules: list[PolicyRule] = field(default_factory=list)
    default: PolicyAction = PolicyAction.deny


def check_command(policy: CommandPolicy, command: str) -> PolicyAction:
    """Return the policy action that applies to `command`."""
    for rule in policy.rules:
        if fnmatch.fnmatch(command, rule.pattern):
            return rule.action
    return policy.default


# ---------------------------------------------------------------------------
# Default Milestone 1A policy
# ---------------------------------------------------------------------------

DEFAULT_POLICY = CommandPolicy(
    rules=[
        # Allowed
        PolicyRule(pattern="pytest *",          action=PolicyAction.allow),
        PolicyRule(pattern="pytest",            action=PolicyAction.allow),
        PolicyRule(pattern="python -m pytest*", action=PolicyAction.allow),
        PolicyRule(pattern="ruff check*",       action=PolicyAction.allow),
        PolicyRule(pattern="mypy*",             action=PolicyAction.allow),
        PolicyRule(pattern="git diff*",         action=PolicyAction.allow),
        PolicyRule(pattern="git status*",       action=PolicyAction.allow),
        # Denied
        PolicyRule(pattern="rm *",              action=PolicyAction.deny),
        PolicyRule(pattern="rm",                action=PolicyAction.deny),
        PolicyRule(pattern="curl *",            action=PolicyAction.deny),
        PolicyRule(pattern="wget *",            action=PolicyAction.deny),
        PolicyRule(pattern="pip install*",      action=PolicyAction.deny),
        PolicyRule(pattern="poetry add*",       action=PolicyAction.deny),
        PolicyRule(pattern="docker *",          action=PolicyAction.deny),
        PolicyRule(pattern="docker",            action=PolicyAction.deny),
    ],
    default=PolicyAction.deny,
)
