"""Tests for the Phase 8 memory layer."""

import time
from pathlib import Path

import pytest

from backbonesdk.core.artifacts.plan import PlanArtifact
from backbonesdk.core.artifacts.review import ReviewArtifact
from backbonesdk.core.artifacts.work import WorkArtifact, EditRecord
from backbonesdk.core.enums import ApprovalStatus, PhaseLabel, WorkflowType
from backbonesdk.core.memory import (
    ArtifactIndex,
    ArtifactRef,
    CompactedState,
    CompactionConfig,
    CompactionContext,
    CompactionTrigger,
    RepoFileEntry,
    RepoMap,
    SessionStore,
    build_repo_map,
    compact,
    should_compact,
)
from backbonesdk.core.workflows.base import PhaseResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _plan(task_id="t1", target_files=None) -> PlanArtifact:
    return PlanArtifact(
        task_id=task_id,
        phase=PhaseLabel.plan,
        summary="fix bug",
        target_files=target_files or ["fix.py"],
        steps=["apply edits"],
        confidence=0.9,
    )


def _work(task_id="t1", open_issues=None) -> WorkArtifact:
    return WorkArtifact(
        task_id=task_id,
        phase=PhaseLabel.work,
        edits=[EditRecord(path="fix.py", new_content="x = 1")],
        commands_run=["write_file('fix.py')"],
        open_issues=open_issues or [],
        self_assessed_confidence=0.9,
    )


def _review(task_id="t1", issues=None) -> ReviewArtifact:
    return ReviewArtifact(
        task_id=task_id,
        phase=PhaseLabel.review,
        issues_found=issues or [],
        approval=ApprovalStatus.approved,
    )


def _result(phase_name: str, artifact=None, success=True, error=None, retries=0) -> PhaseResult:
    return PhaseResult(
        phase_name=phase_name,
        success=success,
        artifact=artifact,
        elapsed_seconds=0.01,
        retries=retries,
        error=error,
    )


# ---------------------------------------------------------------------------
# ArtifactIndex
# ---------------------------------------------------------------------------

def test_artifact_index_add_and_latest():
    index = ArtifactIndex()
    p = _plan()
    index.add(p)
    assert index.latest("plan") is p


def test_artifact_index_latest_returns_most_recent():
    index = ArtifactIndex()
    p1 = _plan(task_id="t1")
    p2 = _plan(task_id="t2")
    index.add(p1)
    index.add(p2)
    assert index.latest("plan") is p2


def test_artifact_index_latest_none_when_missing():
    index = ArtifactIndex()
    assert index.latest("plan") is None


def test_artifact_index_all_for_phase():
    index = ArtifactIndex()
    p = _plan()
    w = _work()
    index.add_all([p, w])
    assert index.all_for_phase("plan") == [p]
    assert index.all_for_phase("work") == [w]


def test_artifact_index_all_for_task():
    index = ArtifactIndex()
    p = _plan(task_id="t1")
    w = _work(task_id="t2")
    index.add_all([p, w])
    assert index.all_for_task("t1") == [p]
    assert index.all_for_task("t2") == [w]


def test_artifact_index_phases_present():
    index = ArtifactIndex()
    index.add(_plan())
    index.add(_work())
    assert index.phases_present() == ["plan", "work"]


def test_artifact_index_len():
    index = ArtifactIndex()
    index.add_all([_plan(), _work()])
    assert len(index) == 2


# ---------------------------------------------------------------------------
# RepoMap / build_repo_map
# ---------------------------------------------------------------------------

def test_repo_map_scans_files(tmp_path):
    (tmp_path / "a.py").write_text("x = 1")
    (tmp_path / "b.py").write_text("y = 2")
    repo_map = build_repo_map(tmp_path)
    paths = repo_map.paths()
    assert "a.py" in paths
    assert "b.py" in paths


def test_repo_map_does_not_read_contents(tmp_path):
    """build_repo_map must not open file contents — verified via os.open monkey-patch."""
    (tmp_path / "secret.py").write_text("SECRET_KEY = 'abc'")

    import builtins
    original_open = builtins.open
    opened_files: list[str] = []

    def tracking_open(file, *args, **kwargs):
        opened_files.append(str(file))
        return original_open(file, *args, **kwargs)

    import unittest.mock as mock
    with mock.patch("builtins.open", side_effect=tracking_open):
        build_repo_map(tmp_path)

    # No file in tmp_path should have been opened for reading content
    assert not any(str(tmp_path) in f for f in opened_files), (
        f"build_repo_map opened file contents: {opened_files}"
    )


def test_repo_map_entries_have_metadata(tmp_path):
    content = "x = 1\n"
    (tmp_path / "mod.py").write_text(content)
    repo_map = build_repo_map(tmp_path)
    entry = repo_map.get("mod.py")
    assert entry is not None
    assert isinstance(entry, RepoFileEntry)
    assert entry.size_bytes == len(content.encode())
    assert entry.modified_ts > 0


def test_repo_map_filter_by_suffix(tmp_path):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.md").write_text("y")
    repo_map = build_repo_map(tmp_path)
    py_files = repo_map.filter_by_suffix(".py")
    assert all(e.path.endswith(".py") for e in py_files)


def test_repo_map_include_suffixes_filter(tmp_path):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.txt").write_text("y")
    repo_map = build_repo_map(tmp_path, include_suffixes=(".py",))
    assert all(e.path.endswith(".py") for e in repo_map.entries)
    assert not any(e.path.endswith(".txt") for e in repo_map.entries)


def test_repo_map_respects_max_entries(tmp_path):
    for i in range(10):
        (tmp_path / f"f{i}.py").write_text("x")
    repo_map = build_repo_map(tmp_path, max_entries=3)
    assert len(repo_map.entries) <= 3


def test_repo_map_skips_hidden_dirs(tmp_path):
    hidden = tmp_path / ".git"
    hidden.mkdir()
    (hidden / "config").write_text("git config")
    (tmp_path / "real.py").write_text("x")
    repo_map = build_repo_map(tmp_path)
    assert not any(".git" in e.path for e in repo_map.entries)


def test_repo_map_raises_on_missing_root(tmp_path):
    from backbonesdk.core.tools.base import ToolError
    with pytest.raises(ToolError):
        build_repo_map(tmp_path / "nonexistent")


# ---------------------------------------------------------------------------
# Compaction triggers — should_compact
# ---------------------------------------------------------------------------

def test_no_triggers_when_no_phases_completed():
    ctx = CompactionContext(token_count=0, phase_count=0, tool_output_chars=0)
    assert should_compact(ctx) == set()


def test_phase_boundary_trigger():
    ctx = CompactionContext(phase_count=1)
    triggers = should_compact(ctx)
    assert CompactionTrigger.phase_boundary in triggers


def test_budget_exceeded_trigger():
    config = CompactionConfig(token_budget=1_000)
    ctx = CompactionContext(token_count=1_001, phase_count=0)
    triggers = should_compact(ctx, config)
    assert CompactionTrigger.budget_exceeded in triggers


def test_tool_output_heavy_trigger():
    config = CompactionConfig(tool_output_char_threshold=100)
    ctx = CompactionContext(tool_output_chars=101, phase_count=0)
    triggers = should_compact(ctx, config)
    assert CompactionTrigger.tool_output_heavy in triggers


def test_multiple_triggers_can_fire():
    config = CompactionConfig(token_budget=100, tool_output_char_threshold=50)
    ctx = CompactionContext(token_count=200, phase_count=2, tool_output_chars=100)
    triggers = should_compact(ctx, config)
    assert CompactionTrigger.phase_boundary in triggers
    assert CompactionTrigger.budget_exceeded in triggers
    assert CompactionTrigger.tool_output_heavy in triggers


def test_exactly_at_budget_does_not_trigger():
    config = CompactionConfig(token_budget=1_000)
    ctx = CompactionContext(token_count=1_000, phase_count=0)
    triggers = should_compact(ctx, config)
    assert CompactionTrigger.budget_exceeded not in triggers


# ---------------------------------------------------------------------------
# compact() — structured output
# ---------------------------------------------------------------------------

def test_compact_records_successful_phase():
    results = [_result("planner", artifact=_plan())]
    state = compact("t1", results)
    assert any("planner" in d and "succeeded" in d for d in state.decisions)


def test_compact_records_failed_phase():
    results = [_result("planner", success=False, error="timeout")]
    state = compact("t1", results)
    assert any("failed" in d and "timeout" in d for d in state.decisions)
    assert any("timeout" in i for i in state.unresolved_issues)


def test_compact_produces_artifact_refs():
    results = [
        _result("planner", artifact=_plan()),
        _result("writer", artifact=_work()),
    ]
    state = compact("t1", results)
    assert len(state.artifact_refs) == 2
    phases = [r.phase for r in state.artifact_refs]
    assert "plan" in phases
    assert "work" in phases


def test_compact_artifact_ref_has_typed_fields():
    results = [_result("planner", artifact=_plan())]
    state = compact("t1", results)
    ref = state.artifact_refs[0]
    assert isinstance(ref, ArtifactRef)
    assert ref.task_id == "t1"
    assert ref.phase == "plan"
    assert ref.artifact_type == "PlanArtifact"
    assert isinstance(ref.summary, str) and ref.summary


def test_compact_extracts_open_issues_from_work():
    work = _work(open_issues=["Could not resolve import X"])
    results = [_result("writer", artifact=work)]
    state = compact("t1", results)
    assert any("Could not resolve import X" in i for i in state.unresolved_issues)


def test_compact_extracts_reviewer_issues():
    review = _review(issues=["Coverage gap: b.py not edited"])
    results = [_result("reviewer", artifact=review)]
    state = compact("t1", results)
    assert any("Coverage gap" in i for i in state.unresolved_issues)


def test_compact_output_is_structured_not_prose():
    """CompactedState fields are typed lists/sets, not a single prose string."""
    results = [_result("planner", artifact=_plan())]
    state = compact("t1", results)
    assert isinstance(state.decisions, list)
    assert isinstance(state.unresolved_issues, list)
    assert isinstance(state.artifact_refs, list)
    assert isinstance(state.triggers, set)
    assert isinstance(state.token_estimate, int)


def test_compact_records_retry_count():
    results = [_result("writer", artifact=_work(), retries=2)]
    state = compact("t1", results)
    assert any("retries=2" in d for d in state.decisions)


# ---------------------------------------------------------------------------
# SessionStore
# ---------------------------------------------------------------------------

def test_session_store_creates_session_lazily():
    store = SessionStore()
    session = store.session("t1")
    assert session.task_id == "t1"
    assert session.results == []


def test_session_store_record_adds_result_and_indexes_artifact():
    store = SessionStore()
    result = _result("planner", artifact=_plan())
    store.record("t1", result)
    assert len(store.session("t1").results) == 1
    assert store.index("t1").latest("plan") is not None


def test_session_store_record_failed_phase_does_not_index_none():
    store = SessionStore()
    store.record("t1", _result("planner", success=False, error="boom"))
    assert store.index("t1").latest("plan") is None


def test_session_store_compact_if_needed_fires_on_phase_boundary():
    store = SessionStore()
    store.record("t1", _result("planner", artifact=_plan()))
    state = store.compact_if_needed("t1")
    assert state is not None
    assert CompactionTrigger.phase_boundary in state.triggers


def test_session_store_compact_returns_structured_state():
    store = SessionStore()
    store.record("t1", _result("planner", artifact=_plan()))
    store.record("t1", _result("writer", artifact=_work()))
    state = store.compact("t1", {CompactionTrigger.phase_boundary})
    assert isinstance(state, CompactedState)
    assert len(state.artifact_refs) == 2


def test_session_store_compacted_state_accessible_after_compaction():
    store = SessionStore()
    store.record("t1", _result("planner", artifact=_plan()))
    store.compact("t1", {CompactionTrigger.phase_boundary})
    assert store.compacted_state("t1") is not None


# ---------------------------------------------------------------------------
# Long-task simulation — proceed from compacted state
# ---------------------------------------------------------------------------

def test_long_task_can_proceed_from_compacted_state():
    """Simulate a long workflow: compact after planner+writer, then use
    the ArtifactIndex to retrieve artifacts for the reviewer without
    replaying the full history."""
    store = SessionStore()

    # Phases 1-2
    plan = _plan()
    work = _work()
    store.record("t1", _result("planner", artifact=plan))
    store.record("t1", _result("writer", artifact=work))

    # Compact — simulating phase boundary trigger
    state = store.compact("t1", {CompactionTrigger.phase_boundary})
    assert len(state.artifact_refs) == 2

    # Phase 3 (reviewer) retrieves prior artifacts from index — no history replay
    retrieved_plan = store.index("t1").latest("plan")
    retrieved_work = store.index("t1").latest("work")

    assert retrieved_plan is plan
    assert retrieved_work is work

    # Reviewer runs with retrieved artifacts
    assert retrieved_plan.target_files == ["fix.py"]
    assert retrieved_work.edits[0].path == "fix.py"


# ---------------------------------------------------------------------------
# Compaction lifecycle — incremental watermark
# ---------------------------------------------------------------------------

def test_compact_if_needed_does_not_refire_without_new_results():
    """After compaction, compact_if_needed with no new results returns None."""
    store = SessionStore()
    store.record("t1", _result("planner", artifact=_plan()))
    # First call — phase_boundary trigger fires
    state = store.compact_if_needed("t1")
    assert state is not None
    # Second call — no new results, watermark == len(results), phase_count == 0
    state2 = store.compact_if_needed("t1")
    assert state2 is None


def test_compaction_context_resets_after_compaction():
    """compaction_context only counts results recorded since last compaction."""
    store = SessionStore()
    store.record("t1", _result("planner", artifact=_plan()))
    store.compact("t1", {CompactionTrigger.phase_boundary})
    ctx = store.compaction_context("t1")
    assert ctx.phase_count == 0


def test_new_result_after_compaction_allows_retrigger():
    """Recording a new result after compaction lets triggers fire again."""
    store = SessionStore()
    store.record("t1", _result("planner", artifact=_plan()))
    store.compact("t1", {CompactionTrigger.phase_boundary})
    # No new results yet — should not trigger
    assert store.compact_if_needed("t1") is None
    # Record a new result
    store.record("t1", _result("writer", artifact=_work()))
    # Now phase_count == 1, phase_boundary should fire
    state = store.compact_if_needed("t1")
    assert state is not None
    assert CompactionTrigger.phase_boundary in state.triggers


def test_next_phase_uses_index_not_raw_results():
    """ArtifactIndex provides O(1) phase lookup; raw results are not needed."""
    store = SessionStore()

    for i in range(5):
        store.record("t1", _result(f"phase_{i}", artifact=_plan(task_id="t1")))

    # Compact after 5 phases
    store.compact("t1", {CompactionTrigger.phase_boundary})

    # All 5 plan artifacts are indexed; latest is accessible without scanning
    plans = store.index("t1").all_for_phase("plan")
    assert len(plans) == 5
    assert store.index("t1").latest("plan") is plans[-1]
