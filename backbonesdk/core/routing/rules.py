from __future__ import annotations

from backbonesdk.core.config import RoutingConfig
from backbonesdk.core.enums import WorkflowType
from backbonesdk.core.routing.base import RoutingContext


def choose_workflow(ctx: RoutingContext) -> tuple[WorkflowType | None, str]:
    """Return the workflow and a reason string for the decision.

    Rules v0:
    - Tasks requiring repo edits AND verification → code_patch.
    - Anything else → None (unroutable; caller should escalate or reject).
    """
    if ctx.requires_repo_edits and ctx.requires_verification:
        return WorkflowType.code_patch, "requires_repo_edits=True and requires_verification=True"
    return None, "task does not meet code_patch criteria (no repo edits or no verification)"


def should_compact(ctx: RoutingContext, config: RoutingConfig) -> tuple[bool, str]:
    """Return whether compaction is needed before the next phase.

    Rule: compact when estimated_context_tokens exceeds context_budget_tokens.
    """
    if ctx.estimated_context_tokens > config.context_budget_tokens:
        return True, (
            f"context estimate {ctx.estimated_context_tokens} tokens "
            f"exceeds budget {config.context_budget_tokens}"
        )
    return False, (
        f"context estimate {ctx.estimated_context_tokens} tokens "
        f"within budget {config.context_budget_tokens}"
    )


def should_escalate(ctx: RoutingContext, config: RoutingConfig) -> tuple[bool, str]:
    """Return whether the run should escalate.

    Rules v0 (all five trigger classes):
    1. planner confidence below threshold
    2. verifier failed >= threshold times
    3. context still too large after compaction
    4. architecture-level ambiguity signalled by caller
    5. policy denied a required action with no safe local alternative
    """
    reasons: list[str] = []

    if ctx.planner_confidence < config.escalation_planner_confidence_threshold:
        reasons.append(
            f"planner_confidence={ctx.planner_confidence:.2f} "
            f"< threshold={config.escalation_planner_confidence_threshold}"
        )
    if ctx.verifier_failure_count >= config.escalation_verifier_failure_threshold:
        reasons.append(
            f"verifier_failure_count={ctx.verifier_failure_count} "
            f">= threshold={config.escalation_verifier_failure_threshold}"
        )
    if ctx.context_still_large_after_compaction:
        reasons.append("context remains too large after compaction")
    if ctx.architecture_ambiguity:
        reasons.append("architecture-level ambiguity flagged")
    if ctx.policy_denial_no_alternative:
        reasons.append("policy denied required action with no safe local alternative")

    if reasons:
        return True, "; ".join(reasons)
    return False, "no escalation triggers met"
