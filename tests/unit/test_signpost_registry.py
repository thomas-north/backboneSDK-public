"""Unit tests for the signpost registry."""

from __future__ import annotations

from pathlib import Path

import pytest

from backbonesdk.core.artifacts.plan import PlanArtifact
from backbonesdk.core.artifacts.task import TaskRequest
from backbonesdk.core.context_hunter import (
    ContextSignpost,
    ContextWindow,
    default_code_signposts,
    hunt_context_window,
)
from backbonesdk.core.enums import WorkflowType
from backbonesdk.core.signpost_registry import (
    SignpostRegistry,
    _split_identifier,
    _strip_test_prefix,
    get_signposts,
)
from backbonesdk.core.workflows.base import PhaseContext
from backbonesdk.core.workflows.code_patch import PlannerPhase


# ---------------------------------------------------------------------------
# SignpostRegistry — basic CRUD
# ---------------------------------------------------------------------------

def test_registry_get_none_returns_default_code_signposts():
    registry = SignpostRegistry()
    result = registry.get(None)
    assert result == default_code_signposts()


def test_registry_get_unknown_key_returns_default_code_signposts():
    registry = SignpostRegistry()
    result = registry.get("unknown_workflow")
    assert result == default_code_signposts()


def test_registry_register_and_get_by_string():
    registry = SignpostRegistry()
    custom = [ContextSignpost(name="custom", goal_terms=["foo"], path_terms=["bar"])]
    registry.register("my_workflow", custom)
    result = registry.get("my_workflow")
    assert len(result) == 1
    assert result[0].name == "custom"


def test_registry_register_and_get_by_enum():
    registry = SignpostRegistry()
    custom = [ContextSignpost(name="code_custom", goal_terms=["patch"], path_terms=["edit"])]
    registry.register(WorkflowType.code_patch, custom)
    result = registry.get(WorkflowType.code_patch)
    assert result[0].name == "code_custom"


def test_registry_string_and_enum_keys_are_equivalent():
    """WorkflowType.code_patch and "code_patch" resolve to the same slot."""
    registry = SignpostRegistry()
    custom = [ContextSignpost(name="equiv", goal_terms=[], path_terms=[])]
    registry.register(WorkflowType.code_patch, custom)
    assert registry.get("code_patch")[0].name == "equiv"
    assert registry.get(WorkflowType.code_patch)[0].name == "equiv"


def test_registry_register_replaces_prior_registration():
    registry = SignpostRegistry()
    first = [ContextSignpost(name="first", goal_terms=[], path_terms=[])]
    second = [ContextSignpost(name="second", goal_terms=[], path_terms=[])]
    registry.register("wf", first)
    registry.register("wf", second)
    result = registry.get("wf")
    assert len(result) == 1
    assert result[0].name == "second"


def test_registry_instances_are_isolated():
    r1 = SignpostRegistry()
    r2 = SignpostRegistry()
    r1.register("wf", [ContextSignpost(name="r1", goal_terms=[], path_terms=[])])
    # r2 should not see r1's registration
    assert r2.get("wf") == default_code_signposts()


def test_registry_get_returns_a_copy():
    """Mutating the returned list must not affect the registry."""
    registry = SignpostRegistry()
    sp = ContextSignpost(name="sp", goal_terms=[], path_terms=[])
    registry.register("wf", [sp])
    result = registry.get("wf")
    result.clear()
    assert len(registry.get("wf")) == 1


# ---------------------------------------------------------------------------
# Default registry via get_signposts helper
# ---------------------------------------------------------------------------

def test_get_signposts_none_returns_default_code_signposts():
    result = get_signposts(None)
    assert result == default_code_signposts()


def test_get_signposts_code_patch_returns_default_code_signposts():
    """The default registry registers code_patch with default_code_signposts."""
    result = get_signposts(WorkflowType.code_patch)
    assert result == default_code_signposts()


def test_get_signposts_document_extract_has_unique_signpost_names():
    result = get_signposts("document_extract")
    names = {sp.name for sp in result}
    assert "extraction" in names
    assert "document" in names
    assert "matrix_worker" in names
    # Should differ from default code signposts
    code_names = {sp.name for sp in default_code_signposts()}
    assert names != code_names


def test_get_signposts_uses_custom_registry():
    custom_registry = SignpostRegistry()
    sp = ContextSignpost(name="injected", goal_terms=["injected"], path_terms=["injected"])
    custom_registry.register("my_wf", [sp])
    result = get_signposts("my_wf", registry=custom_registry)
    assert result[0].name == "injected"


def test_get_signposts_custom_registry_does_not_affect_default_registry():
    custom_registry = SignpostRegistry()
    custom_registry.register(WorkflowType.code_patch, [])
    # Default registry should be unaffected
    result = get_signposts(WorkflowType.code_patch)
    assert result == default_code_signposts()


# ---------------------------------------------------------------------------
# from_fail_to_pass factory
# ---------------------------------------------------------------------------

def test_from_fail_to_pass_empty_input_returns_empty():
    result = SignpostRegistry.from_fail_to_pass([])
    assert result == []


def test_from_fail_to_pass_derives_module_from_file_stem():
    tests = ["testing/io/test_saferepr.py::test_simple_repr"]
    signposts = SignpostRegistry.from_fail_to_pass(tests)
    module_sp = next(sp for sp in signposts if sp.name == "fail_to_pass_module")
    assert "saferepr" in module_sp.path_terms
    assert "saferepr" in module_sp.goal_terms


def test_from_fail_to_pass_strips_test_prefix_from_stem():
    tests = ["tests/test_validator.py::test_check"]
    signposts = SignpostRegistry.from_fail_to_pass(tests)
    module_sp = next(sp for sp in signposts if sp.name == "fail_to_pass_module")
    # "test_validator" → strip "test_" → "validator"
    assert "validator" in module_sp.path_terms
    assert "test_validator" not in module_sp.path_terms


def test_from_fail_to_pass_derives_member_terms_from_method_names():
    tests = ["tests/test_foo.py::TestBar::test_broken_getattribute"]
    signposts = SignpostRegistry.from_fail_to_pass(tests)
    member_sp = next(sp for sp in signposts if sp.name == "fail_to_pass_member")
    # class "Bar" (stripped Test), method "broken_getattribute" (stripped test_)
    assert "bar" in member_sp.path_terms
    assert "broken" in member_sp.path_terms
    assert "getattribute" in member_sp.path_terms


def test_from_fail_to_pass_deduplicated_across_tests():
    tests = [
        "tests/test_saferepr.py::test_simple",
        "tests/test_saferepr.py::test_complex",
    ]
    signposts = SignpostRegistry.from_fail_to_pass(tests)
    module_sp = next(sp for sp in signposts if sp.name == "fail_to_pass_module")
    # "saferepr" appears twice but should only be in path_terms once
    assert module_sp.path_terms.count("saferepr") == 1


def test_from_fail_to_pass_module_has_high_boost():
    tests = ["tests/test_mymodule.py::test_thing"]
    signposts = SignpostRegistry.from_fail_to_pass(tests)
    module_sp = next(sp for sp in signposts if sp.name == "fail_to_pass_module")
    assert module_sp.boost >= 8.0  # substantially higher than code signpost boosts


def test_from_fail_to_pass_member_has_lower_boost_than_module():
    tests = ["tests/test_mymodule.py::TestClass::test_method"]
    signposts = SignpostRegistry.from_fail_to_pass(tests)
    module_sp = next(sp for sp in signposts if sp.name == "fail_to_pass_module")
    member_sp = next(sp for sp in signposts if sp.name == "fail_to_pass_member")
    assert module_sp.boost > member_sp.boost


def test_from_fail_to_pass_no_member_signpost_when_only_path_given():
    """Identifiers with no :: separator produce module terms only."""
    tests = ["tests/test_mymodule.py"]
    signposts = SignpostRegistry.from_fail_to_pass(tests)
    names = {sp.name for sp in signposts}
    assert "fail_to_pass_module" in names
    assert "fail_to_pass_member" not in names


def test_from_fail_to_pass_integrates_with_hunt_context_window():
    """Signposts from from_fail_to_pass actually influence context window selection."""
    fail_to_pass = ["tests/test_saferepr.py::test_simple_repr"]
    signposts = SignpostRegistry.from_fail_to_pass(fail_to_pass)

    candidates = [
        "src/saferepr.py",
        "src/unrelated_module.py",
        "src/another_module.py",
    ]
    window = hunt_context_window(
        "fix repr handling",
        candidates,
        signposts=signposts,
    )

    # saferepr.py should be ranked first due to the high-boost module signpost
    assert window.selected_paths[0] == "src/saferepr.py"
    assert "fail_to_pass_module" in window.active_signposts


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def test_strip_test_prefix_removes_test_underscore():
    assert _strip_test_prefix("test_validator") == "validator"


def test_strip_test_prefix_removes_test_camel():
    assert _strip_test_prefix("TestValidator") == "Validator"


def test_strip_test_prefix_leaves_other_names_unchanged():
    assert _strip_test_prefix("validator") == "validator"
    assert _strip_test_prefix("Validator") == "Validator"


def test_split_identifier_snake_case():
    assert _split_identifier("safe_repr") == ["safe", "repr"]


def test_split_identifier_single_word():
    assert _split_identifier("saferepr") == ["saferepr"]


def test_split_identifier_camel_case():
    result = _split_identifier("SafeRepr")
    assert "safe" in result
    assert "repr" in result


def test_split_identifier_empty_string():
    assert _split_identifier("") == []


# ---------------------------------------------------------------------------
# PlannerPhase integration — registry signposts used on the default path
# ---------------------------------------------------------------------------

def test_planner_nl_whole_fixture_uses_registry_signposts(tmp_path):
    """PlannerPhase should use registry signposts (not just defaults) on the
    direct hunt_context_window path (i.e., when no _context_hunter is injected).

    We verify this by checking that a goal with 'validation' activates the
    'validation' signpost from code_patch's registry entry, which is recorded
    in the plan's risks.
    """
    fixture = tmp_path / "fixture"
    src = fixture / "src"
    src.mkdir(parents=True)
    (src / "validator.py").write_text("def validate(x): return x\n")
    for idx in range(5):
        (src / f"helper_{idx}.py").write_text(f"VALUE = {idx}\n")

    selected: list[str] = []

    def selector(goal: str, candidates: list[str]) -> list[str]:
        selected.extend(candidates)
        return ["src/validator.py"]

    task = TaskRequest(
        task_id="t-registry",
        workflow=WorkflowType.code_patch,
        repo_path=fixture,
        user_goal="fix failing validator policy check",
        context={
            "nl_mode": True,
            "nl_discovery_mode": "whole_fixture",
            "_fixture_dir": fixture,
            "_nl_file_selector": selector,
            # No _context_hunter injected — exercises the default registry path
        },
    )

    artifact = PlannerPhase().run(PhaseContext(task=task))
    assert isinstance(artifact, PlanArtifact)
    assert artifact.target_files == ["src/validator.py"]

    # The 'validation' signpost should have been active (goal contains "validator",
    # "policy", "check") and recorded in risks
    signpost_risks = [r for r in artifact.risks if "context hunter signposts:" in r]
    assert signpost_risks, (
        f"Expected a signpost risk entry; got risks={artifact.risks}"
    )
    assert "validation" in signpost_risks[0]


# ---------------------------------------------------------------------------
# get_signposts — memory_store integration
# ---------------------------------------------------------------------------

def test_get_signposts_memory_store_adjusts_boosts(tmp_path):
    """100% hit rate for 'validation' → boost > 3.0 (baseline)."""
    from backbonesdk.core.memory.signpost_memory import SignpostMemoryStore, SignpostOutcomeEntry
    store = SignpostMemoryStore(tmp_path / "outcomes.jsonl")
    for _ in range(3):
        store.append(SignpostOutcomeEntry(
            task_id="t-001", workflow_type="code_patch",
            timestamp="2026-04-15T00:00:00Z",
            active_signpost_names=["validation"],
            selected_paths=["src/validator.py"], candidate_count=10, narrowed_count=1,
            edited_paths=["src/validator.py"], verifier_passed=True,
            selection_hit=True, selection_precision=1.0, selection_recall=1.0,
            goal_token_sample=["validate"],
        ))
    sps = get_signposts(WorkflowType.code_patch, memory_store=store, min_samples=3)
    validation = next(sp for sp in sps if sp.name == "validation")
    assert validation.boost > 3.0  # baseline is 3.0; 100% hit → ×1.5 → 4.5


def test_get_signposts_memory_store_below_min_samples_unmodified(tmp_path):
    """Fewer than min_samples entries → boosts unchanged."""
    from backbonesdk.core.context_hunter import default_code_signposts
    from backbonesdk.core.memory.signpost_memory import SignpostMemoryStore, SignpostOutcomeEntry
    store = SignpostMemoryStore(tmp_path / "outcomes.jsonl")
    store.append(SignpostOutcomeEntry(
        task_id="t-001", workflow_type="code_patch",
        timestamp="2026-04-15T00:00:00Z",
        active_signpost_names=["validation"],
        selected_paths=["src/validator.py"], candidate_count=10, narrowed_count=1,
        edited_paths=["src/validator.py"], verifier_passed=True,
        selection_hit=True, selection_precision=1.0, selection_recall=1.0,
        goal_token_sample=["validate"],
    ))
    sps = get_signposts(WorkflowType.code_patch, memory_store=store, min_samples=3)
    baseline = {sp.name: sp.boost for sp in default_code_signposts()}
    for sp in sps:
        if sp.name in baseline:
            assert sp.boost == pytest.approx(baseline[sp.name])


def test_get_signposts_memory_store_none_no_regression():
    """Passing memory_store=None returns unmodified boosts (no side effects)."""
    from backbonesdk.core.context_hunter import default_code_signposts
    sps = get_signposts(WorkflowType.code_patch, memory_store=None)
    baseline = default_code_signposts()
    for sp, base in zip(sps, baseline):
        assert sp.boost == pytest.approx(base.boost)
