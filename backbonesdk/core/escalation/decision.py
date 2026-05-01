"""Escalation decision logic for Phase 10.

``decide_escalation`` is a pure function: given a RoutingContext and config,
it returns an EscalationResult if any trigger is met, or None if the run
can proceed locally.

All five trigger classes are evaluated independently so multiple can fire
in the same call.
"""

from __future__ import annotations

from backbonesdk.core.config import RoutingConfig
from backbonesdk.core.escalation.remote_config import RemoteProviderConfig
from backbonesdk.core.escalation.result import EscalationResult, EscalationTrigger
from backbonesdk.core.routing.base import RoutingContext


def decide_escalation(
    task_id: str,
    ctx: RoutingContext,
    config: RoutingConfig | None = None,
    remote: RemoteProviderConfig | None = None,
) -> EscalationResult | None:
    """Evaluate all escalation triggers and return an EscalationResult, or None.

    Returns
    -------
    EscalationResult
        If one or more triggers fire.  Always non-silent, always carries reasons.
    None
        If the run can proceed locally without escalation.

    Trigger evaluation order
    ------------------------
    1. ``low_planner_confidence``         — planner_confidence < threshold
    2. ``repeated_verifier_failure``      — verifier_failure_count >= threshold
    3. ``context_too_large_after_compaction`` — context still too large after compacting
    4. ``architecture_ambiguity``         — caller signals architectural uncertainty
    5. ``policy_denial_no_alternative``   — a required action was policy-denied
    """
    cfg = config or RoutingConfig()
    # Prefer explicit override; fall back to RoutingConfig.remote_fallback slot.
    remote_cfg = remote if remote is not None else cfg.remote_fallback

    triggers: list[EscalationTrigger] = []
    reasons: list[str] = []

    # 1. Low planner confidence
    if ctx.planner_confidence < cfg.escalation_planner_confidence_threshold:
        triggers.append(EscalationTrigger.low_planner_confidence)
        reasons.append(
            f"planner_confidence={ctx.planner_confidence:.2f} is below "
            f"threshold={cfg.escalation_planner_confidence_threshold}"
        )

    # 2. Repeated verifier failure
    if ctx.verifier_failure_count >= cfg.escalation_verifier_failure_threshold:
        triggers.append(EscalationTrigger.repeated_verifier_failure)
        reasons.append(
            f"verifier failed {ctx.verifier_failure_count} time(s), "
            f"threshold={cfg.escalation_verifier_failure_threshold}"
        )

    # 3. Context still too large after compaction
    if ctx.context_still_large_after_compaction:
        triggers.append(EscalationTrigger.context_too_large_after_compaction)
        reasons.append(
            "context remains above budget after compaction — "
            "task may be too large for local execution"
        )

    # 4. Architecture-level ambiguity
    if ctx.architecture_ambiguity:
        triggers.append(EscalationTrigger.architecture_ambiguity)
        reasons.append(
            "architecture-level ambiguity detected — "
            "local models cannot safely resolve cross-cutting design decisions"
        )

    # 5. Policy denial with no safe local alternative
    if ctx.policy_denial_no_alternative:
        triggers.append(EscalationTrigger.policy_denial_no_alternative)
        reasons.append(
            "a required action was denied by policy and no safe local "
            "alternative exists — manual intervention required"
        )

    if not triggers:
        return None

    return EscalationResult(
        task_id=task_id,
        triggers=triggers,
        reasons=reasons,
        remote_provider=remote_cfg.name,
        silent=False,
    )
