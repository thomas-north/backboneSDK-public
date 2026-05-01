"""Tests for the Phase 10 escalation layer."""

from __future__ import annotations

import pytest

from backbonesdk.core.config import RemoteFallbackConfig, RoutingConfig
from backbonesdk.core.escalation import (
    EscalationResult,
    EscalationTrigger,
    RemoteProviderConfig,
    decide_escalation,
)
from backbonesdk.core.routing.base import RoutingContext
from backbonesdk.core.routing.rules import should_escalate
from backbonesdk.core.telemetry import TelemetryLogger, TelemetryStore
from backbonesdk.core.workflows.base import PhaseResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ctx(**kwargs) -> RoutingContext:
    """Build a RoutingContext with safe defaults (no escalation triggers)."""
    defaults = dict(
        planner_confidence=1.0,
        verifier_failure_count=0,
        context_still_large_after_compaction=False,
        architecture_ambiguity=False,
        policy_denial_no_alternative=False,
    )
    defaults.update(kwargs)
    return RoutingContext(**defaults)


def _cfg(**kwargs) -> RoutingConfig:
    defaults = dict(
        escalation_planner_confidence_threshold=0.4,
        escalation_verifier_failure_threshold=2,
    )
    defaults.update(kwargs)
    return RoutingConfig(**defaults)


def _phase_result(phase_name="planner", success=True, elapsed=1.0) -> PhaseResult:
    return PhaseResult(
        phase_name=phase_name, success=success,
        artifact=None, elapsed_seconds=elapsed, retries=0,
    )


# ---------------------------------------------------------------------------
# EscalationResult schema
# ---------------------------------------------------------------------------

def test_escalation_result_requires_triggers():
    with pytest.raises(ValueError, match="at least one trigger"):
        EscalationResult(task_id="t1", triggers=[], reasons=["x"])


def test_escalation_result_requires_reasons():
    with pytest.raises(ValueError, match="at least one reason"):
        EscalationResult(task_id="t1", triggers=[EscalationTrigger.architecture_ambiguity], reasons=[])


def test_escalation_result_silent_must_be_false():
    with pytest.raises(ValueError, match="silent must always be False"):
        EscalationResult(
            task_id="t1",
            triggers=[EscalationTrigger.architecture_ambiguity],
            reasons=["x"],
            silent=True,
        )


def test_escalation_result_is_immutable():
    r = EscalationResult(
        task_id="t1",
        triggers=[EscalationTrigger.repeated_verifier_failure],
        reasons=["verifier failed 2 times"],
    )
    with pytest.raises(Exception):
        r.silent = True  # type: ignore[misc]


def test_escalation_result_trigger_names():
    r = EscalationResult(
        task_id="t1",
        triggers=[
            EscalationTrigger.low_planner_confidence,
            EscalationTrigger.architecture_ambiguity,
        ],
        reasons=["conf low", "ambiguity"],
    )
    names = r.trigger_names()
    assert "low_planner_confidence" in names
    assert "architecture_ambiguity" in names


# ---------------------------------------------------------------------------
# decide_escalation — local success does not escalate
# ---------------------------------------------------------------------------

def test_no_escalation_when_no_triggers_met():
    ctx = _ctx()
    result = decide_escalation("t1", ctx, _cfg())
    assert result is None


def test_no_escalation_exactly_at_confidence_threshold():
    """Confidence exactly at threshold does not trigger (strictly less than)."""
    ctx = _ctx(planner_confidence=0.4)
    result = decide_escalation("t1", ctx, _cfg(escalation_planner_confidence_threshold=0.4))
    assert result is None


def test_no_escalation_exactly_at_verifier_threshold_minus_one():
    ctx = _ctx(verifier_failure_count=1)
    result = decide_escalation("t1", ctx, _cfg(escalation_verifier_failure_threshold=2))
    assert result is None


# ---------------------------------------------------------------------------
# decide_escalation — each trigger class
# ---------------------------------------------------------------------------

def test_escalation_low_planner_confidence():
    ctx = _ctx(planner_confidence=0.2)
    result = decide_escalation("t1", ctx, _cfg(escalation_planner_confidence_threshold=0.4))
    assert result is not None
    assert EscalationTrigger.low_planner_confidence in result.triggers
    assert any("planner_confidence" in r for r in result.reasons)


def test_escalation_repeated_verifier_failure():
    ctx = _ctx(verifier_failure_count=2)
    result = decide_escalation("t1", ctx, _cfg(escalation_verifier_failure_threshold=2))
    assert result is not None
    assert EscalationTrigger.repeated_verifier_failure in result.triggers
    assert any("verifier" in r for r in result.reasons)


def test_escalation_context_too_large_after_compaction():
    ctx = _ctx(context_still_large_after_compaction=True)
    result = decide_escalation("t1", ctx)
    assert result is not None
    assert EscalationTrigger.context_too_large_after_compaction in result.triggers
    assert any("compaction" in r for r in result.reasons)


def test_escalation_architecture_ambiguity():
    ctx = _ctx(architecture_ambiguity=True)
    result = decide_escalation("t1", ctx)
    assert result is not None
    assert EscalationTrigger.architecture_ambiguity in result.triggers
    assert any("ambiguity" in r for r in result.reasons)


def test_escalation_policy_denial_no_alternative():
    ctx = _ctx(policy_denial_no_alternative=True)
    result = decide_escalation("t1", ctx)
    assert result is not None
    assert EscalationTrigger.policy_denial_no_alternative in result.triggers
    assert any("policy" in r for r in result.reasons)


def test_multiple_triggers_fire_simultaneously():
    ctx = _ctx(
        planner_confidence=0.1,
        verifier_failure_count=3,
        architecture_ambiguity=True,
    )
    result = decide_escalation("t1", ctx, _cfg())
    assert result is not None
    assert EscalationTrigger.low_planner_confidence in result.triggers
    assert EscalationTrigger.repeated_verifier_failure in result.triggers
    assert EscalationTrigger.architecture_ambiguity in result.triggers
    assert len(result.reasons) == 3


# ---------------------------------------------------------------------------
# Escalation is never silent
# ---------------------------------------------------------------------------

def test_escalation_result_silent_is_always_false():
    ctx = _ctx(architecture_ambiguity=True)
    result = decide_escalation("t1", ctx)
    assert result is not None
    assert result.silent is False


# ---------------------------------------------------------------------------
# Placeholder remote provider path
# ---------------------------------------------------------------------------

def test_remote_provider_config_defaults():
    cfg = RemoteProviderConfig()
    assert cfg.name == "none"
    assert cfg.enabled is False


def test_remote_provider_config_is_immutable():
    cfg = RemoteProviderConfig()
    with pytest.raises(Exception):
        cfg.enabled = True  # type: ignore[misc]


def test_decide_escalation_uses_remote_provider_name():
    ctx = _ctx(architecture_ambiguity=True)
    remote = RemoteProviderConfig(name="anthropic", enabled=False)
    result = decide_escalation("t1", ctx, remote=remote)
    assert result is not None
    assert result.remote_provider == "anthropic"


def test_decide_escalation_default_remote_is_none_stub():
    ctx = _ctx(policy_denial_no_alternative=True)
    result = decide_escalation("t1", ctx)
    assert result is not None
    assert result.remote_provider == "none"


def test_remote_fallback_config_in_routing_config():
    """RemoteFallbackConfig is accessible via RoutingConfig as a typed slot."""
    cfg = RoutingConfig()
    assert cfg.remote_fallback.name == "none"
    assert cfg.remote_fallback.enabled is False


def test_remote_fallback_config_is_configurable():
    cfg = RoutingConfig(remote_fallback=RemoteFallbackConfig(name="openai", enabled=False))
    assert cfg.remote_fallback.name == "openai"


def test_decide_escalation_uses_routing_config_remote_fallback():
    """When no explicit remote arg is given, remote_fallback from RoutingConfig is used."""
    cfg = RoutingConfig(remote_fallback=RemoteFallbackConfig(name="openai", enabled=False))
    ctx = _ctx(architecture_ambiguity=True)
    result = decide_escalation("t1", ctx, config=cfg)
    assert result is not None
    assert result.remote_provider == "openai"


def test_remote_provider_config_is_alias_for_remote_fallback_config():
    """RemoteProviderConfig and RemoteFallbackConfig are the same type."""
    from backbonesdk.core.escalation import RemoteProviderConfig
    from backbonesdk.core.config import RemoteFallbackConfig
    assert RemoteProviderConfig is RemoteFallbackConfig


# ---------------------------------------------------------------------------
# Escalation reasons are queryable via telemetry
# ---------------------------------------------------------------------------

def test_escalation_triggers_stored_in_telemetry():
    """EscalationResult.trigger_names() maps to PhaseEvent.escalation_triggers."""
    store = TelemetryStore()
    logger = TelemetryLogger(store)

    ctx = _ctx(verifier_failure_count=2, architecture_ambiguity=True)
    escalation = decide_escalation("t1", ctx, _cfg())
    assert escalation is not None

    result = _phase_result("verifier", success=False)
    logger.log_phase(
        "r1", "t1", "code_patch", result,
        escalation_triggers=escalation.trigger_names(),
        escalation_reasons=escalation.reasons,
    )

    phases = store.phases_for_run("r1")
    assert len(phases) == 1
    stored_triggers = phases[0].escalation_triggers
    assert "repeated_verifier_failure" in stored_triggers
    assert "architecture_ambiguity" in stored_triggers


def test_escalation_reasons_stored_and_retrievable_at_phase_level():
    """Human-readable reason text round-trips through the phase telemetry path."""
    store = TelemetryStore()
    logger = TelemetryLogger(store)

    ctx = _ctx(verifier_failure_count=2, architecture_ambiguity=True)
    escalation = decide_escalation("t1", ctx, _cfg())
    assert escalation is not None

    result = _phase_result("verifier", success=False)
    logger.log_phase(
        "r1", "t1", "code_patch", result,
        escalation_triggers=escalation.trigger_names(),
        escalation_reasons=escalation.reasons,
    )

    phases = store.phases_for_run("r1")
    stored_reasons = phases[0].escalation_reasons
    assert any("verifier" in r for r in stored_reasons)
    assert any("ambiguity" in r or "architecture" in r for r in stored_reasons)


def test_escalation_reasons_preserved_in_telemetry_via_run_record():
    """Escalation reasons round-trip through the run-level telemetry path."""
    from backbonesdk.core.telemetry import run_event_to_run_record

    store = TelemetryStore()
    logger = TelemetryLogger(store)

    ctx = _ctx(planner_confidence=0.1)
    escalation = decide_escalation("t1", ctx, _cfg())
    assert escalation is not None

    results = [_phase_result("planner", success=False)]
    logger.log_run(
        "r1", "t1", "code_patch", results,
        route={"should_escalate": "True", "escalation_triggers": ",".join(escalation.trigger_names())},
        result="escalated",
    )

    run = store.run_event("r1")
    assert run.result == "escalated"
    assert "low_planner_confidence" in run.route["escalation_triggers"]

    record = run_event_to_run_record(run)
    assert record.result.value == "escalated"
    assert "low_planner_confidence" in record.route["escalation_triggers"]


# ---------------------------------------------------------------------------
# should_escalate in routing rules (covers all five triggers)
# ---------------------------------------------------------------------------

def test_routing_rules_no_escalation_with_safe_context():
    ctx = _ctx()
    escalate, reason = should_escalate(ctx, _cfg())
    assert escalate is False
    assert "no escalation" in reason


def test_routing_rules_escalates_on_low_confidence():
    ctx = _ctx(planner_confidence=0.1)
    escalate, reason = should_escalate(ctx, _cfg())
    assert escalate is True
    assert "planner_confidence" in reason


def test_routing_rules_escalates_on_verifier_failures():
    ctx = _ctx(verifier_failure_count=2)
    escalate, reason = should_escalate(ctx, _cfg())
    assert escalate is True
    assert "verifier_failure_count" in reason


def test_routing_rules_escalates_on_large_context():
    ctx = _ctx(context_still_large_after_compaction=True)
    escalate, reason = should_escalate(ctx, _cfg())
    assert escalate is True
    assert "compaction" in reason


def test_routing_rules_escalates_on_architecture_ambiguity():
    ctx = _ctx(architecture_ambiguity=True)
    escalate, reason = should_escalate(ctx, _cfg())
    assert escalate is True
    assert "ambiguity" in reason


def test_routing_rules_escalates_on_policy_denial():
    ctx = _ctx(policy_denial_no_alternative=True)
    escalate, reason = should_escalate(ctx, _cfg())
    assert escalate is True
    assert "policy" in reason
