from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from backbonesdk.core.enums import PhaseRole, WorkflowType


@dataclass
class RoutingContext:
    """All inputs the router uses to make decisions.

    Callers populate the fields they know; the router treats unset
    optional fields as 'not applicable'.
    """

    # Workflow selection inputs
    requires_repo_edits: bool = False
    requires_verification: bool = False

    # Compaction inputs
    estimated_context_tokens: int = 0

    # Escalation inputs
    verifier_failure_count: int = 0
    planner_confidence: float = 1.0
    context_still_large_after_compaction: bool = False
    architecture_ambiguity: bool = False
    policy_denial_no_alternative: bool = False

    # Phase being routed (drives model selection)
    phase_role: PhaseRole = PhaseRole.writer


@dataclass
class RouteDecision:
    """The output of the router: what to run, with which model, and why.

    `reasons` is a list of human-readable strings explaining each decision.
    It is stored in RunRecord.route so runs are auditable.
    """

    workflow: WorkflowType | None = None
    model: str = ""
    should_compact: bool = False
    should_escalate: bool = False
    reasons: list[str] = field(default_factory=list)

    def as_run_record_route(self) -> dict[str, str]:
        """Serialise to the dict[str, str] shape expected by RunRecord.route."""
        return {
            "workflow": self.workflow.value if self.workflow else "none",
            "model": self.model,
            "should_compact": str(self.should_compact),
            "should_escalate": str(self.should_escalate),
            "reasons": " | ".join(self.reasons),
        }


@runtime_checkable
class ModelAssistedRoutingHook(Protocol):
    """Optional hook for LLM-assisted routing. Inactive in Milestone 1A.

    Implementations may inspect the context and suggest overrides to the
    deterministic decision. The rule-based router always runs first; this
    hook may only add information, not remove safety constraints.
    """

    def suggest(self, ctx: RoutingContext, decision: RouteDecision) -> RouteDecision:
        """Return an optionally-modified copy of `decision`. Must not mutate input."""
        ...
