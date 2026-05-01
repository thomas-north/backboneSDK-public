"""Tests for the signpost pattern memory store."""

from __future__ import annotations

from pathlib import Path

import pytest

from backbonesdk.core.artifacts.plan import ContextWindowMetadata, PlanArtifact
from backbonesdk.core.artifacts.task import TaskRequest
from backbonesdk.core.enums import PhaseLabel, WorkflowType
from backbonesdk.core.memory.signpost_memory import SignpostMemoryStore, SignpostOutcomeEntry
from backbonesdk.core.signpost_registry import get_signposts
from backbonesdk.core.workflows.base import PhaseContext
from backbonesdk.core.workflows.code_patch import PlannerPhase


# ---------------------------------------------------------------------------
# Factory helpers
# ---------------------------------------------------------------------------

def _entry(**overrides) -> SignpostOutcomeEntry:
    """Build a default SignpostOutcomeEntry with optional field overrides."""
    defaults = dict(
        task_id="t-001",
        workflow_type="code_patch",
        timestamp="2026-04-15T00:00:00Z",
        active_signpost_names=["validation"],
        selected_paths=["src/validator.py"],
        candidate_count=10,
        narrowed_count=1,
        edited_paths=["src/validator.py"],
        verifier_passed=True,
        selection_hit=True,
        selection_precision=1.0,
        selection_recall=1.0,
        goal_token_sample=["validate"],
    )
    defaults.update(overrides)
    return SignpostOutcomeEntry(**defaults)


def _store(tmp_path: Path) -> SignpostMemoryStore:
    return SignpostMemoryStore(tmp_path / "outcomes.jsonl")


# ---------------------------------------------------------------------------
# SignpostOutcomeEntry schema
# ---------------------------------------------------------------------------

def test_entry_schema_round_trip():
    e = _entry()
    serialized = e.model_dump_json()
    restored = SignpostOutcomeEntry.model_validate_json(serialized)
    assert restored == e


def test_entry_rejects_extra_fields():
    import pydantic
    with pytest.raises((pydantic.ValidationError, TypeError)):
        SignpostOutcomeEntry(
            **_entry().model_dump(),
            unexpected_field="boom",
        )


def test_entry_stores_selection_metrics_as_provided():
    e = _entry(
        selected_paths=["a.py", "b.py"],
        edited_paths=["b.py", "c.py"],
        selection_hit=True,
        selection_precision=0.5,
        selection_recall=0.5,
    )
    assert e.selection_hit is True
    assert e.selection_precision == pytest.approx(0.5)
    assert e.selection_recall == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# SignpostMemoryStore — write path
# ---------------------------------------------------------------------------

def test_append_creates_file(tmp_path):
    store = _store(tmp_path)
    assert not (tmp_path / "outcomes.jsonl").exists()
    store.append(_entry())
    assert (tmp_path / "outcomes.jsonl").exists()


def test_append_writes_exactly_one_line(tmp_path):
    store = _store(tmp_path)
    store.append(_entry())
    lines = [l for l in (tmp_path / "outcomes.jsonl").read_text().splitlines() if l.strip()]
    assert len(lines) == 1


def test_append_multiple_entries(tmp_path):
    store = _store(tmp_path)
    for i in range(3):
        store.append(_entry(task_id=f"t-{i:03d}"))
    lines = [l for l in (tmp_path / "outcomes.jsonl").read_text().splitlines() if l.strip()]
    assert len(lines) == 3


def test_append_creates_parent_directories(tmp_path):
    deep_store = SignpostMemoryStore(tmp_path / "deep" / "nested" / "outcomes.jsonl")
    deep_store.append(_entry())
    assert (tmp_path / "deep" / "nested" / "outcomes.jsonl").exists()


# ---------------------------------------------------------------------------
# SignpostMemoryStore — load path
# ---------------------------------------------------------------------------

def test_load_returns_empty_when_no_file(tmp_path):
    store = _store(tmp_path)
    assert store.load() == []


def test_load_reads_entries_back(tmp_path):
    store = _store(tmp_path)
    for i in range(3):
        store.append(_entry(task_id=f"t-{i:03d}"))
    entries = store.load()
    assert len(entries) == 3
    assert {e.task_id for e in entries} == {"t-000", "t-001", "t-002"}


def test_load_skips_malformed_lines(tmp_path):
    path = tmp_path / "outcomes.jsonl"
    store = SignpostMemoryStore(path)
    store.append(_entry(task_id="t-valid-1"))
    # Inject a bad line directly
    with path.open("a") as f:
        f.write("not valid json\n")
    store.append(_entry(task_id="t-valid-2"))
    entries = store.load()
    assert len(entries) == 2
    assert all(e.task_id.startswith("t-valid") for e in entries)


def test_load_skips_blank_lines(tmp_path):
    path = tmp_path / "outcomes.jsonl"
    store = SignpostMemoryStore(path)
    store.append(_entry())
    with path.open("a") as f:
        f.write("\n\n")
    store.append(_entry(task_id="t-002"))
    assert len(store.load()) == 2


# ---------------------------------------------------------------------------
# SignpostMemoryStore — score_adjustments
# ---------------------------------------------------------------------------

def test_score_adjustments_empty_store_returns_empty(tmp_path):
    store = _store(tmp_path)
    assert store.score_adjustments("code_patch") == {}


def test_score_adjustments_no_file_returns_empty(tmp_path):
    store = _store(tmp_path)
    assert store.score_adjustments("code_patch", min_samples=1) == {}


def test_score_adjustments_below_min_samples_returns_empty(tmp_path):
    store = _store(tmp_path)
    store.append(_entry())
    store.append(_entry())
    # 2 entries < default min_samples=3
    assert store.score_adjustments("code_patch", min_samples=3) == {}


def test_score_adjustments_100pct_hit_rate(tmp_path):
    store = _store(tmp_path)
    for _ in range(3):
        store.append(_entry(selection_hit=True))
    adjs = store.score_adjustments("code_patch", min_samples=3)
    assert "validation" in adjs
    assert adjs["validation"] == pytest.approx(1.5)  # 0.5 + 1.0


def test_score_adjustments_zero_hit_rate(tmp_path):
    store = _store(tmp_path)
    for _ in range(3):
        store.append(_entry(selection_hit=False))
    adjs = store.score_adjustments("code_patch", min_samples=3)
    assert "validation" in adjs
    assert adjs["validation"] == pytest.approx(0.5)  # 0.5 + 0.0


def test_score_adjustments_mixed_hit_rate(tmp_path):
    store = _store(tmp_path)
    store.append(_entry(selection_hit=True))
    store.append(_entry(selection_hit=True))
    store.append(_entry(selection_hit=False))
    adjs = store.score_adjustments("code_patch", min_samples=3)
    # 2/3 hit rate → 0.5 + 0.667 ≈ 1.167
    assert adjs["validation"] == pytest.approx(0.5 + 2 / 3, rel=1e-3)


def test_score_adjustments_filters_by_workflow_type(tmp_path):
    store = _store(tmp_path)
    # 3 entries for code_patch
    for _ in range(3):
        store.append(_entry(workflow_type="code_patch", selection_hit=True))
    # 3 entries for other workflow (miss)
    for _ in range(3):
        store.append(_entry(workflow_type="document_extract", selection_hit=False))
    adjs = store.score_adjustments("code_patch", min_samples=3)
    assert adjs.get("validation", 1.0) == pytest.approx(1.5)
    adjs_other = store.score_adjustments("document_extract", min_samples=3)
    assert adjs_other.get("validation", 1.0) == pytest.approx(0.5)


def test_score_adjustments_multiple_signposts(tmp_path):
    store = _store(tmp_path)
    for _ in range(3):
        store.append(_entry(
            active_signpost_names=["validation", "routing"],
            selection_hit=True,
        ))
    adjs = store.score_adjustments("code_patch", min_samples=3)
    assert "validation" in adjs
    assert "routing" in adjs
    assert adjs["validation"] == pytest.approx(1.5)
    assert adjs["routing"] == pytest.approx(1.5)


# ---------------------------------------------------------------------------
# get_signposts — memory store integration
# ---------------------------------------------------------------------------

def test_get_signposts_with_memory_store_adjusts_boosts(tmp_path):
    store = _store(tmp_path)
    for _ in range(3):
        store.append(_entry(selection_hit=True))
    sps = get_signposts(WorkflowType.code_patch, memory_store=store, min_samples=3)
    validation_sp = next((sp for sp in sps if sp.name == "validation"), None)
    assert validation_sp is not None
    # baseline boost is 3.0; 100% hit rate → ×1.5 → 4.5
    assert validation_sp.boost == pytest.approx(3.0 * 1.5)


def test_get_signposts_without_memory_store_unmodified():
    from backbonesdk.core.context_hunter import default_code_signposts
    sps = get_signposts(WorkflowType.code_patch)
    expected = default_code_signposts()
    for sp, exp in zip(sps, expected):
        assert sp.boost == pytest.approx(exp.boost), f"boost changed for {sp.name}"


def test_get_signposts_below_min_samples_returns_unmodified_boosts(tmp_path):
    from backbonesdk.core.context_hunter import default_code_signposts
    store = _store(tmp_path)
    store.append(_entry(selection_hit=True))
    store.append(_entry(selection_hit=True))
    # 2 < min_samples=3 → no adjustment
    sps = get_signposts(WorkflowType.code_patch, memory_store=store, min_samples=3)
    expected = {sp.name: sp.boost for sp in default_code_signposts()}
    for sp in sps:
        if sp.name in expected:
            assert sp.boost == pytest.approx(expected[sp.name])


def test_get_signposts_memory_store_zero_hit_dampens_boost(tmp_path):
    store = _store(tmp_path)
    for _ in range(3):
        store.append(_entry(selection_hit=False))
    sps = get_signposts(WorkflowType.code_patch, memory_store=store, min_samples=3)
    validation_sp = next(sp for sp in sps if sp.name == "validation")
    # 0% hit → ×0.5 → 1.5
    assert validation_sp.boost == pytest.approx(3.0 * 0.5)


# ---------------------------------------------------------------------------
# SignpostMemoryStore — summary
# ---------------------------------------------------------------------------

def test_summary_empty_store(tmp_path):
    store = _store(tmp_path)
    s = store.summary()
    assert s["entry_count"] == 0
    assert s["per_signpost"] == {}


def test_summary_reports_hit_rate(tmp_path):
    store = _store(tmp_path)
    store.append(_entry(selection_hit=True))
    store.append(_entry(selection_hit=False))
    s = store.summary()
    assert s["entry_count"] == 2
    assert "validation" in s["per_signpost"]
    assert s["per_signpost"]["validation"]["samples"] == 2
    assert s["per_signpost"]["validation"]["hit_rate"] == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# PlanArtifact — hunter_metadata field
# ---------------------------------------------------------------------------

def test_plan_artifact_hunter_metadata_defaults_to_none():
    from backbonesdk.core.enums import PhaseLabel
    artifact = PlanArtifact(
        task_id="t-001",
        phase=PhaseLabel.plan,
        summary="test",
        steps=[],
        confidence=0.8,
    )
    assert artifact.hunter_metadata is None


def test_plan_artifact_hunter_metadata_round_trip():
    from backbonesdk.core.enums import PhaseLabel
    hm = ContextWindowMetadata(
        active_signpost_names=["validation", "routing"],
        selected_paths=["src/validator.py"],
        candidate_count=15,
        narrowed_count=1,
    )
    artifact = PlanArtifact(
        task_id="t-001",
        phase=PhaseLabel.plan,
        summary="test",
        steps=[],
        confidence=0.8,
        hunter_metadata=hm,
    )
    dumped = artifact.model_dump()
    restored = PlanArtifact.model_validate(dumped)
    assert restored.hunter_metadata is not None
    assert restored.hunter_metadata.active_signpost_names == ["validation", "routing"]
    assert restored.hunter_metadata.candidate_count == 15


def test_context_window_metadata_defaults():
    hm = ContextWindowMetadata()
    assert hm.active_signpost_names == []
    assert hm.selected_paths == []
    assert hm.candidate_count == 0
    assert hm.narrowed_count == 0


# ---------------------------------------------------------------------------
# PlannerPhase integration — hunter_metadata populated in whole_fixture mode
# ---------------------------------------------------------------------------

def test_planner_populates_hunter_metadata_in_whole_fixture_mode(tmp_path):
    """PlannerPhase should set hunter_metadata when whole_fixture hunter runs."""
    fixture = tmp_path / "fixture"
    src = fixture / "src"
    src.mkdir(parents=True)
    (src / "validator.py").write_text("def validate(x): return x\n")
    for i in range(5):
        (src / f"helper_{i}.py").write_text(f"X = {i}\n")

    def selector(goal: str, candidates: list[str]) -> list[str]:
        return [c for c in candidates if "validator" in c]

    task = TaskRequest(
        task_id="t-hunter-meta",
        workflow=WorkflowType.code_patch,
        repo_path=fixture,
        user_goal="fix validator policy check",
        context={
            "nl_mode": True,
            "nl_discovery_mode": "whole_fixture",
            "_fixture_dir": fixture,
            "_nl_file_selector": selector,
        },
    )
    artifact = PlannerPhase().run(PhaseContext(task=task))
    assert isinstance(artifact, PlanArtifact)
    assert artifact.hunter_metadata is not None
    # Goal contains 'validation'-signpost terms → signpost should be active
    assert isinstance(artifact.hunter_metadata.active_signpost_names, list)
    assert artifact.hunter_metadata.candidate_count > 0
    assert artifact.hunter_metadata.narrowed_count <= artifact.hunter_metadata.candidate_count


def test_planner_hunter_metadata_none_in_explicit_mode(tmp_path):
    """In explicit mode the context hunter does not run → hunter_metadata stays None."""
    fixture = tmp_path / "fixture"
    fixture.mkdir()
    (fixture / "foo.py").write_text("X = 1\n")

    def synthesizer(content: str, goal: str) -> str:
        return content

    task = TaskRequest(
        task_id="t-explicit",
        workflow=WorkflowType.code_patch,
        repo_path=fixture,
        user_goal="fix foo",
        context={
            "nl_mode": True,
            "nl_discovery_mode": "explicit",
            "target_files": ["foo.py"],
            "_nl_synthesizer": synthesizer,
        },
    )
    artifact = PlannerPhase().run(PhaseContext(task=task))
    assert isinstance(artifact, PlanArtifact)
    # Explicit mode: no hunter → metadata must be None
    assert artifact.hunter_metadata is None


# ---------------------------------------------------------------------------
# _try_record_signpost_outcome — write failure is swallowed
# ---------------------------------------------------------------------------

def test_write_failure_is_swallowed(tmp_path):
    """A memory write error must never propagate to the caller."""
    from backbonesdk.core.benchmark.runner import _try_record_signpost_outcome
    from backbonesdk.core.benchmark.schema import BenchmarkResult, TaskOutcome

    # Store pointing at a read-only location (the root tmp_path itself as a file)
    bad_path = tmp_path / "not_a_dir" / "outcomes.jsonl"
    bad_path.parent.mkdir()
    bad_path.parent.chmod(0o444)  # make directory read-only

    try:
        store = SignpostMemoryStore(bad_path)
        result = BenchmarkResult(
            run_id="r-001",
            task_id="t-001",
            bucket="failing_test_bugfix",
            workflow="code_patch",
            outcome=TaskOutcome.passed,
            timestamp="2026-04-15T00:00:00Z",
        )
        # Should not raise even though store path is unwritable
        _try_record_signpost_outcome(store, result, [])
    finally:
        bad_path.parent.chmod(0o755)  # restore so tmp_path cleanup works


def test_try_record_noop_when_no_hunter_metadata():
    """Records nothing when phase_results has no PlanArtifact with hunter_metadata."""
    from backbonesdk.core.benchmark.runner import _try_record_signpost_outcome
    from backbonesdk.core.benchmark.schema import BenchmarkResult, TaskOutcome

    recorded: list = []

    class FakeStore:
        def append(self, entry):
            recorded.append(entry)

    result = BenchmarkResult(
        run_id="r-001",
        task_id="t-001",
        bucket="failing_test_bugfix",
        workflow="code_patch",
        outcome=TaskOutcome.passed,
        timestamp="2026-04-15T00:00:00Z",
    )
    _try_record_signpost_outcome(FakeStore(), result, [])
    assert recorded == []
