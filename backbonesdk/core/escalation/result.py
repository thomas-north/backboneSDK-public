"""Escalation result types for Phase 10.

EscalationTrigger enumerates all reasons a run may be escalated.
EscalationResult is the typed outcome when escalation is decided.

Escalation is never silent: an EscalationResult always carries at least
one trigger and at least one reason string.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class EscalationTrigger(str, Enum):
    """All recognised escalation trigger classes.

    Values are used as-is in telemetry ``escalation_triggers`` lists so
    they are queryable without any translation layer.
    """

    low_planner_confidence = "low_planner_confidence"
    repeated_verifier_failure = "repeated_verifier_failure"
    context_too_large_after_compaction = "context_too_large_after_compaction"
    architecture_ambiguity = "architecture_ambiguity"
    policy_denial_no_alternative = "policy_denial_no_alternative"


@dataclass(frozen=True)
class EscalationResult:
    """The outcome when the escalation decision function fires.

    Fields
    ------
    task_id:
        The task that triggered escalation.
    triggers:
        One or more ``EscalationTrigger`` values that caused escalation.
        Always non-empty.
    reasons:
        Human-readable explanation for each trigger, in the same order.
        Always non-empty and parallel to ``triggers``.
    remote_provider:
        Name of the fallback provider to hand off to, e.g. ``"anthropic"``.
        ``"none"`` when no remote provider is configured (stub / Milestone 1A).
    silent:
        Always ``False``.  Escalation must never happen without an explicit
        result.  This field exists to make the contract inspectable in tests.
    """

    task_id: str
    triggers: list[EscalationTrigger] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    remote_provider: str = "none"
    silent: bool = False

    def __post_init__(self) -> None:
        if not self.triggers:
            raise ValueError("EscalationResult must have at least one trigger")
        if not self.reasons:
            raise ValueError("EscalationResult must have at least one reason")
        if self.silent:
            raise ValueError("EscalationResult.silent must always be False")

    def trigger_names(self) -> list[str]:
        """Return trigger values as strings (for telemetry escalation_triggers)."""
        return [t.value for t in self.triggers]
