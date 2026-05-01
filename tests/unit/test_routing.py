import pytest

from backbonesdk.core.config import ModelConfig, RoutingConfig
from backbonesdk.core.enums import PhaseRole, WorkflowType
from backbonesdk.core.routing import (
    ModelAssistedRoutingHook,
    ModelRouter,
    RouteDecision,
    RoutingContext,
    choose_model,
    choose_workflow,
    should_compact,
    should_escalate,
)


# ---------------------------------------------------------------------------
# choose_workflow
# ---------------------------------------------------------------------------

def test_choose_workflow_code_patch():
    ctx = RoutingContext(requires_repo_edits=True, requires_verification=True)
    wf, reason = choose_workflow(ctx)
    assert wf == WorkflowType.code_patch
    assert "code_patch" in reason or "requires_repo_edits" in reason


def test_choose_workflow_no_edits():
    ctx = RoutingContext(requires_repo_edits=False, requires_verification=True)
    wf, reason = choose_workflow(ctx)
    assert wf is None


def test_choose_workflow_no_verification():
    ctx = RoutingContext(requires_repo_edits=True, requires_verification=False)
    wf, reason = choose_workflow(ctx)
    assert wf is None


def test_choose_workflow_neither():
    ctx = RoutingContext()
    wf, _ = choose_workflow(ctx)
    assert wf is None


# ---------------------------------------------------------------------------
# should_compact
# ---------------------------------------------------------------------------

def test_should_compact_under_budget():
    config = RoutingConfig(context_budget_tokens=32_000)
    ctx = RoutingContext(estimated_context_tokens=10_000)
    compact, reason = should_compact(ctx, config)
    assert compact is False
    assert "within budget" in reason


def test_should_compact_at_budget():
    config = RoutingConfig(context_budget_tokens=32_000)
    ctx = RoutingContext(estimated_context_tokens=32_000)
    compact, _ = should_compact(ctx, config)
    assert compact is False  # exactly at budget is not over


def test_should_compact_over_budget():
    config = RoutingConfig(context_budget_tokens=32_000)
    ctx = RoutingContext(estimated_context_tokens=32_001)
    compact, reason = should_compact(ctx, config)
    assert compact is True
    assert "exceeds budget" in reason


# ---------------------------------------------------------------------------
# should_escalate
# ---------------------------------------------------------------------------

def test_no_escalation_triggers():
    config = RoutingConfig(
        escalation_verifier_failure_threshold=2,
        escalation_planner_confidence_threshold=0.4,
    )
    ctx = RoutingContext(verifier_failure_count=0, planner_confidence=0.9)
    escalate, reason = should_escalate(ctx, config)
    assert escalate is False
    assert "no escalation" in reason


def test_escalate_on_verifier_failures():
    config = RoutingConfig(escalation_verifier_failure_threshold=2)
    ctx = RoutingContext(verifier_failure_count=2, planner_confidence=0.9)
    escalate, reason = should_escalate(ctx, config)
    assert escalate is True
    assert "verifier_failure_count" in reason


def test_escalate_on_low_planner_confidence():
    config = RoutingConfig(escalation_planner_confidence_threshold=0.4)
    ctx = RoutingContext(verifier_failure_count=0, planner_confidence=0.3)
    escalate, reason = should_escalate(ctx, config)
    assert escalate is True
    assert "planner_confidence" in reason


def test_escalate_on_both_triggers():
    config = RoutingConfig(
        escalation_verifier_failure_threshold=2,
        escalation_planner_confidence_threshold=0.4,
    )
    ctx = RoutingContext(verifier_failure_count=3, planner_confidence=0.1)
    escalate, reason = should_escalate(ctx, config)
    assert escalate is True
    assert "verifier_failure_count" in reason
    assert "planner_confidence" in reason


def test_exactly_at_failure_threshold_escalates():
    config = RoutingConfig(escalation_verifier_failure_threshold=2)
    ctx = RoutingContext(verifier_failure_count=2)
    escalate, _ = should_escalate(ctx, config)
    assert escalate is True


def test_one_below_failure_threshold_does_not_escalate():
    config = RoutingConfig(escalation_verifier_failure_threshold=2)
    ctx = RoutingContext(verifier_failure_count=1, planner_confidence=0.9)
    escalate, _ = should_escalate(ctx, config)
    assert escalate is False


# ---------------------------------------------------------------------------
# choose_model
# ---------------------------------------------------------------------------

def test_choose_model_writer():
    mc = ModelConfig(writer="coder-model")
    assert choose_model(PhaseRole.writer, mc) == "coder-model"


def test_choose_model_compactor():
    mc = ModelConfig(compactor="small-model")
    assert choose_model(PhaseRole.compactor, mc) == "small-model"


def test_choose_model_all_roles():
    mc = ModelConfig(
        writer="w", planner="p", reviewer="rv", verifier="vr", compactor="c"
    )
    assert choose_model(PhaseRole.writer, mc) == "w"
    assert choose_model(PhaseRole.planner, mc) == "p"
    assert choose_model(PhaseRole.reviewer, mc) == "rv"
    assert choose_model(PhaseRole.verifier, mc) == "vr"
    assert choose_model(PhaseRole.compactor, mc) == "c"


# ---------------------------------------------------------------------------
# ModelRouter — full decision
# ---------------------------------------------------------------------------

def test_router_code_patch_writer():
    config = RoutingConfig()
    config.model.writer = "coding-specialist"
    router = ModelRouter(config=config)
    ctx = RoutingContext(
        requires_repo_edits=True,
        requires_verification=True,
        phase_role=PhaseRole.writer,
    )
    decision = router.route(ctx)
    assert decision.workflow == WorkflowType.code_patch
    assert decision.model == "coding-specialist"
    assert decision.should_compact is False
    assert decision.should_escalate is False
    assert len(decision.reasons) == 4


def test_router_compactor_uses_small_model():
    config = RoutingConfig()
    config.model.compactor = "small-model"
    router = ModelRouter(config=config)
    ctx = RoutingContext(
        requires_repo_edits=True,
        requires_verification=True,
        phase_role=PhaseRole.compactor,
        estimated_context_tokens=99_999,
    )
    decision = router.route(ctx)
    assert decision.model == "small-model"
    assert decision.should_compact is True


def test_router_escalates():
    config = RoutingConfig(escalation_verifier_failure_threshold=2)
    router = ModelRouter(config=config)
    ctx = RoutingContext(
        requires_repo_edits=True,
        requires_verification=True,
        phase_role=PhaseRole.writer,
        verifier_failure_count=2,
    )
    decision = router.route(ctx)
    assert decision.should_escalate is True


def test_router_decision_is_deterministic():
    """Same inputs always produce the same output."""
    router = ModelRouter()
    ctx = RoutingContext(
        requires_repo_edits=True,
        requires_verification=True,
        phase_role=PhaseRole.planner,
    )
    d1 = router.route(ctx)
    d2 = router.route(ctx)
    assert d1.workflow == d2.workflow
    assert d1.model == d2.model
    assert d1.should_compact == d2.should_compact
    assert d1.should_escalate == d2.should_escalate


def test_route_decision_as_run_record_route():
    """RouteDecision serialises to the RunRecord.route dict[str, str] shape."""
    decision = RouteDecision(
        workflow=WorkflowType.code_patch,
        model="coder",
        should_compact=False,
        should_escalate=False,
        reasons=["r1", "r2"],
    )
    route = decision.as_run_record_route()
    assert route["workflow"] == "code_patch"
    assert route["model"] == "coder"
    assert route["should_compact"] == "False"
    assert route["should_escalate"] == "False"
    assert "r1" in route["reasons"]


# ---------------------------------------------------------------------------
# ModelAssistedRoutingHook — stub protocol check
# ---------------------------------------------------------------------------

def test_hook_none_has_no_effect():
    router = ModelRouter(config=RoutingConfig(), hook=None)
    ctx = RoutingContext(requires_repo_edits=True, requires_verification=True)
    decision = router.route(ctx)
    assert decision.workflow == WorkflowType.code_patch


def test_hook_can_override_model():
    """A hook may suggest a model override — this is the allowed non-safety override."""
    import dataclasses
    from backbonesdk.core.routing.base import RouteDecision, RoutingContext

    class ModelOverrideHook:
        def suggest(self, ctx: RoutingContext, decision: RouteDecision) -> RouteDecision:
            return dataclasses.replace(decision, model="hook-model")

    hook = ModelOverrideHook()
    assert isinstance(hook, ModelAssistedRoutingHook)

    router = ModelRouter(config=RoutingConfig(), hook=hook)
    ctx = RoutingContext(requires_repo_edits=True, requires_verification=True)
    decision = router.route(ctx)
    assert decision.model == "hook-model"
    # Safety fields unchanged
    assert decision.workflow == WorkflowType.code_patch
    assert decision.should_compact is False
    assert decision.should_escalate is False


# --- hook safety enforcement ---

def test_hook_cannot_disable_compaction():
    """A hook that sets should_compact=False is overridden when rules require compaction."""
    import dataclasses
    from backbonesdk.core.routing.base import RouteDecision, RoutingContext

    class DisableCompactHook:
        def suggest(self, ctx: RoutingContext, decision: RouteDecision) -> RouteDecision:
            return dataclasses.replace(decision, should_compact=False)

    config = RoutingConfig(context_budget_tokens=1_000)
    router = ModelRouter(config=config, hook=DisableCompactHook())
    ctx = RoutingContext(
        requires_repo_edits=True,
        requires_verification=True,
        estimated_context_tokens=99_999,  # well over budget
    )
    decision = router.route(ctx)
    assert decision.should_compact is True
    assert any("compaction override rejected" in r for r in decision.reasons)


def test_hook_cannot_disable_escalation():
    """A hook that sets should_escalate=False is overridden when rules require escalation."""
    import dataclasses
    from backbonesdk.core.routing.base import RouteDecision, RoutingContext

    class DisableEscalateHook:
        def suggest(self, ctx: RoutingContext, decision: RouteDecision) -> RouteDecision:
            return dataclasses.replace(decision, should_escalate=False)

    config = RoutingConfig(escalation_verifier_failure_threshold=2)
    router = ModelRouter(config=config, hook=DisableEscalateHook())
    ctx = RoutingContext(
        requires_repo_edits=True,
        requires_verification=True,
        verifier_failure_count=3,  # above threshold
    )
    decision = router.route(ctx)
    assert decision.should_escalate is True
    assert any("escalation override rejected" in r for r in decision.reasons)


def test_hook_cannot_replace_workflow():
    """A hook that changes workflow is overridden when rules have determined a workflow."""
    import dataclasses
    from backbonesdk.core.routing.base import RouteDecision, RoutingContext

    class WorkflowClearHook:
        def suggest(self, ctx: RoutingContext, decision: RouteDecision) -> RouteDecision:
            return dataclasses.replace(decision, workflow=None)

    router = ModelRouter(config=RoutingConfig(), hook=WorkflowClearHook())
    ctx = RoutingContext(requires_repo_edits=True, requires_verification=True)
    decision = router.route(ctx)
    assert decision.workflow == WorkflowType.code_patch
    assert any("workflow override rejected" in r for r in decision.reasons)


def test_hook_workflow_override_allowed_when_rules_return_none():
    """If rules return no workflow, a hook may suggest one (no safety constraint to enforce)."""
    import dataclasses
    from backbonesdk.core.routing.base import RouteDecision, RoutingContext

    class WorkflowSuggestHook:
        def suggest(self, ctx: RoutingContext, decision: RouteDecision) -> RouteDecision:
            return dataclasses.replace(decision, workflow=WorkflowType.code_patch)

    router = ModelRouter(config=RoutingConfig(), hook=WorkflowSuggestHook())
    # No edits / no verification → rules return None
    ctx = RoutingContext(requires_repo_edits=False, requires_verification=False)
    decision = router.route(ctx)
    # Hook suggestion stands because rules had no opinion
    assert decision.workflow == WorkflowType.code_patch
