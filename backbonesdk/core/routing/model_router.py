from __future__ import annotations

import dataclasses

from backbonesdk.core.config import ModelConfig, RoutingConfig
from backbonesdk.core.enums import PhaseRole, WorkflowType
from backbonesdk.core.routing.base import ModelAssistedRoutingHook, RouteDecision, RoutingContext
from backbonesdk.core.routing.rules import choose_workflow, should_compact, should_escalate


def choose_model(role: PhaseRole, model_config: ModelConfig) -> str:
    """Return the configured model name for a given phase role."""
    return getattr(model_config, role.value)


class ModelRouter:
    """Assembles a full RouteDecision from a RoutingContext.

    Decision order:
    1. Workflow selection (rules-first, deterministic).
    2. Model selection (config-driven by phase role).
    3. Compaction flag.
    4. Escalation flag.
    5. Optional model-assisted hook (inactive stub by default).
    """

    def __init__(
        self,
        config: RoutingConfig | None = None,
        hook: ModelAssistedRoutingHook | None = None,
    ) -> None:
        self._config = config or RoutingConfig()
        self._hook = hook  # None = model-assisted routing is off

    def route(self, ctx: RoutingContext) -> RouteDecision:
        """Produce a RouteDecision for the given context."""
        reasons: list[str] = []

        workflow, wf_reason = choose_workflow(ctx)
        reasons.append(f"workflow: {wf_reason}")

        model = choose_model(ctx.phase_role, self._config.model)
        reasons.append(f"model[{ctx.phase_role.value}]: {model}")

        compact, compact_reason = should_compact(ctx, self._config)
        reasons.append(f"compact: {compact_reason}")

        escalate, escalate_reason = should_escalate(ctx, self._config)
        reasons.append(f"escalate: {escalate_reason}")

        decision = RouteDecision(
            workflow=workflow,
            model=model,
            should_compact=compact,
            should_escalate=escalate,
            reasons=reasons,
        )

        if self._hook is not None:
            decision = self._hook.suggest(ctx, decision)
            decision = self._enforce_safety(decision, workflow, compact, escalate)

        return decision

    def _enforce_safety(
        self,
        decision: RouteDecision,
        rule_workflow: "WorkflowType | None",
        rule_compact: bool,
        rule_escalate: bool,
    ) -> RouteDecision:
        """Re-apply deterministic safety constraints after the hook runs.

        The hook may suggest a model override or add reasons, but it must not:
        - disable compaction required by rules
        - disable escalation required by rules
        - weaken the workflow chosen by deterministic routing
        """
        clamped_reasons = list(decision.reasons)
        compact = decision.should_compact
        escalate = decision.should_escalate
        workflow = decision.workflow

        if rule_compact and not compact:
            compact = True
            clamped_reasons.append("hook: compaction override rejected — rules require compaction")

        if rule_escalate and not escalate:
            escalate = True
            clamped_reasons.append("hook: escalation override rejected — rules require escalation")

        if rule_workflow is not None and workflow != rule_workflow:
            workflow = rule_workflow
            clamped_reasons.append(
                f"hook: workflow override rejected — rules selected {rule_workflow.value!r}"
            )

        return dataclasses.replace(
            decision,
            workflow=workflow,
            should_compact=compact,
            should_escalate=escalate,
            reasons=clamped_reasons,
        )
