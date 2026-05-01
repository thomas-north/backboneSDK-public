"""Tests for the Phase 9 telemetry layer."""

from __future__ import annotations

import pytest

from backbonesdk.core.artifacts.verification import CheckResult, VerificationArtifact
from backbonesdk.core.enums import RunResult, VerificationStatus, WorkflowType
from backbonesdk.core.telemetry import (
    PhaseEvent,
    RunEvent,
    TelemetryLogger,
    TelemetryStore,
    run_event_to_run_record,
)
from backbonesdk.core.workflows.base import PhaseResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _phase_result(
    phase_name: str = "planner",
    success: bool = True,
    elapsed: float = 1.0,
    retries: int = 0,
    error: str | None = None,
    artifact=None,
) -> PhaseResult:
    return PhaseResult(
        phase_name=phase_name,
        success=success,
        artifact=artifact,
        elapsed_seconds=elapsed,
        retries=retries,
        error=error,
    )


def _verification_artifact(checks: list[CheckResult]) -> VerificationArtifact:
    all_passed = all(c.passed for c in checks)
    return VerificationArtifact(
        task_id="t1",
        checks=checks,
        final_status=VerificationStatus.passed if all_passed else VerificationStatus.failed,
        escalation_required=False,
    )


def _store() -> TelemetryStore:
    return TelemetryStore()  # in-memory


# ---------------------------------------------------------------------------
# PhaseEvent schema
# ---------------------------------------------------------------------------

def test_phase_event_defaults():
    e = PhaseEvent(run_id="r1", task_id="t1", workflow="code_patch", phase_name="planner")
    assert e.model_name == ""
    assert e.success is True
    assert e.retries == 0
    assert e.error == ""
    assert e.verifier_results == []
    assert e.escalation_triggers == []
    assert e.human_intervention is False
    assert e.recorded_at > 0


def test_phase_event_is_immutable():
    e = PhaseEvent(run_id="r1", task_id="t1", workflow="code_patch", phase_name="planner")
    with pytest.raises(Exception):
        e.success = False  # type: ignore[misc]


def test_run_event_defaults():
    e = RunEvent(run_id="r1", task_id="t1", workflow="code_patch")
    assert e.route == {}
    assert e.phase_timings == {}
    assert e.total_elapsed_seconds == 0.0
    assert e.result == "success"
    assert e.human_intervention is False
    assert e.recorded_at > 0


def test_run_event_is_immutable():
    e = RunEvent(run_id="r1", task_id="t1", workflow="code_patch")
    with pytest.raises(Exception):
        e.result = "failure"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# TelemetryStore — write and read back
# ---------------------------------------------------------------------------

def test_store_record_and_retrieve_phase_event():
    store = _store()
    e = PhaseEvent(
        run_id="r1", task_id="t1", workflow="code_patch",
        phase_name="planner", model_name="qwen3",
        success=True, elapsed_seconds=1.5, retries=0,
    )
    store.record_phase(e)
    phases = store.phases_for_run("r1")
    assert len(phases) == 1
    p = phases[0]
    assert p.run_id == "r1"
    assert p.phase_name == "planner"
    assert p.model_name == "qwen3"
    assert p.elapsed_seconds == pytest.approx(1.5)
    assert p.success is True


def test_store_record_and_retrieve_run_event():
    store = _store()
    e = RunEvent(
        run_id="r1", task_id="t1", workflow="code_patch",
        route={"workflow": "code_patch", "model": "qwen3"},
        phase_timings={"planner": 1.0, "writer": 3.2},
        total_elapsed_seconds=4.2,
        result="success",
    )
    store.record_run(e)
    retrieved = store.run_event("r1")
    assert retrieved is not None
    assert retrieved.run_id == "r1"
    assert retrieved.route == {"workflow": "code_patch", "model": "qwen3"}
    assert retrieved.phase_timings == {"planner": 1.0, "writer": 3.2}
    assert retrieved.total_elapsed_seconds == pytest.approx(4.2)
    assert retrieved.result == "success"


def test_store_run_event_returns_none_for_unknown_run():
    store = _store()
    assert store.run_event("nonexistent") is None


def test_store_phases_for_run_empty_when_no_events():
    store = _store()
    assert store.phases_for_run("r1") == []


def test_store_multiple_phase_events_ordered_by_recorded_at():
    store = _store()
    for i, phase in enumerate(["planner", "writer", "reviewer", "verifier"]):
        e = PhaseEvent(
            run_id="r1", task_id="t1", workflow="code_patch",
            phase_name=phase,
            recorded_at=float(i),
        )
        store.record_phase(e)
    phases = store.phases_for_run("r1")
    assert [p.phase_name for p in phases] == ["planner", "writer", "reviewer", "verifier"]


def test_store_failed_phase_event_records_error():
    store = _store()
    e = PhaseEvent(
        run_id="r1", task_id="t1", workflow="code_patch",
        phase_name="writer", success=False, error="timeout",
    )
    store.record_phase(e)
    phases = store.phases_for_run("r1")
    assert phases[0].success is False
    assert phases[0].error == "timeout"


def test_store_verifier_results_round_trip():
    """Full {name, passed, detail} dicts survive SQLite serialisation."""
    store = _store()
    checks = [
        {"name": "file_exists", "passed": True, "detail": "ok"},
        {"name": "non_empty", "passed": False, "detail": "file was empty"},
        {"name": "pytest_collect", "passed": True, "detail": "5 tests found"},
    ]
    e = PhaseEvent(
        run_id="r1", task_id="t1", workflow="code_patch",
        phase_name="verifier",
        verifier_results=checks,
    )
    store.record_phase(e)
    retrieved = store.phases_for_run("r1")[0]
    assert retrieved.verifier_results == checks


def test_store_escalation_triggers_round_trip():
    store = _store()
    e = PhaseEvent(
        run_id="r1", task_id="t1", workflow="code_patch",
        phase_name="planner",
        escalation_triggers=["low_confidence", "budget_exceeded"],
    )
    store.record_phase(e)
    phases = store.phases_for_run("r1")
    assert phases[0].escalation_triggers == ["low_confidence", "budget_exceeded"]


def test_store_human_intervention_flag_persists():
    store = _store()
    e = PhaseEvent(
        run_id="r1", task_id="t1", workflow="code_patch",
        phase_name="reviewer", human_intervention=True,
    )
    store.record_phase(e)
    phases = store.phases_for_run("r1")
    assert phases[0].human_intervention is True


def test_store_retries_persists():
    store = _store()
    e = PhaseEvent(
        run_id="r1", task_id="t1", workflow="code_patch",
        phase_name="writer", retries=2,
    )
    store.record_phase(e)
    phases = store.phases_for_run("r1")
    assert phases[0].retries == 2


def test_store_runs_for_task():
    store = _store()
    store.record_run(RunEvent(run_id="r1", task_id="t1", workflow="code_patch"))
    store.record_run(RunEvent(run_id="r2", task_id="t1", workflow="code_patch"))
    store.record_run(RunEvent(run_id="r3", task_id="t2", workflow="code_patch"))
    t1_runs = store.runs_for_task("t1")
    assert len(t1_runs) == 2
    assert {r.run_id for r in t1_runs} == {"r1", "r2"}


def test_store_all_runs():
    store = _store()
    store.record_run(RunEvent(run_id="r1", task_id="t1", workflow="code_patch"))
    store.record_run(RunEvent(run_id="r2", task_id="t2", workflow="code_patch"))
    assert len(store.all_runs()) == 2


def test_store_record_run_is_idempotent():
    """record_run with same run_id replaces the row without error."""
    store = _store()
    e1 = RunEvent(run_id="r1", task_id="t1", workflow="code_patch", result="success")
    e2 = RunEvent(run_id="r1", task_id="t1", workflow="code_patch", result="failure")
    store.record_run(e1)
    store.record_run(e2)
    retrieved = store.run_event("r1")
    assert retrieved.result == "failure"


def test_store_persists_to_filesystem(tmp_path):
    db_file = tmp_path / "runs.db"
    store1 = TelemetryStore(db_file)
    store1.record_run(RunEvent(run_id="r1", task_id="t1", workflow="code_patch"))
    store1.close()

    store2 = TelemetryStore(db_file)
    assert store2.run_event("r1") is not None
    store2.close()


# ---------------------------------------------------------------------------
# TelemetryLogger
# ---------------------------------------------------------------------------

def test_logger_log_phase_records_event():
    store = _store()
    logger = TelemetryLogger(store)
    result = _phase_result("planner", elapsed=2.3, retries=1)
    event = logger.log_phase("r1", "t1", "code_patch", result, model_name="qwen3")
    assert isinstance(event, PhaseEvent)
    assert event.phase_name == "planner"
    assert event.model_name == "qwen3"
    assert event.elapsed_seconds == pytest.approx(2.3)
    assert event.retries == 1
    phases = store.phases_for_run("r1")
    assert len(phases) == 1
    assert phases[0].phase_name == "planner"


def test_logger_log_phase_records_failure():
    store = _store()
    logger = TelemetryLogger(store)
    result = _phase_result("writer", success=False, error="boom")
    event = logger.log_phase("r1", "t1", "code_patch", result)
    assert event.success is False
    assert event.error == "boom"


def test_logger_log_phase_records_escalation_triggers():
    store = _store()
    logger = TelemetryLogger(store)
    result = _phase_result("planner")
    event = logger.log_phase(
        "r1", "t1", "code_patch", result,
        escalation_triggers=["low_confidence"],
    )
    assert event.escalation_triggers == ["low_confidence"]


def test_logger_log_phase_records_human_intervention():
    store = _store()
    logger = TelemetryLogger(store)
    result = _phase_result("reviewer")
    event = logger.log_phase("r1", "t1", "code_patch", result, human_intervention=True)
    assert event.human_intervention is True


def test_logger_log_run_sums_elapsed():
    store = _store()
    logger = TelemetryLogger(store)
    results = [
        _phase_result("planner", elapsed=1.0),
        _phase_result("writer", elapsed=2.5),
        _phase_result("reviewer", elapsed=0.5),
    ]
    event = logger.log_run("r1", "t1", "code_patch", results, result="success")
    assert event.total_elapsed_seconds == pytest.approx(4.0)


def test_logger_log_run_records_phase_timings():
    """log_run populates phase_timings from phase_results."""
    store = _store()
    logger = TelemetryLogger(store)
    results = [
        _phase_result("planner", elapsed=0.8),
        _phase_result("writer", elapsed=3.1),
    ]
    event = logger.log_run("r1", "t1", "code_patch", results)
    assert event.phase_timings == {"planner": pytest.approx(0.8), "writer": pytest.approx(3.1)}
    # verify persisted
    run = store.run_event("r1")
    assert run.phase_timings["planner"] == pytest.approx(0.8)
    assert run.phase_timings["writer"] == pytest.approx(3.1)


def test_logger_log_run_records_route():
    store = _store()
    logger = TelemetryLogger(store)
    results = [_phase_result("planner")]
    route = {"workflow": "code_patch", "model": "qwen3", "reason": "default"}
    logger.log_run("r1", "t1", "code_patch", results, route=route)
    run = store.run_event("r1")
    assert run.route == route


def test_logger_log_run_result_persisted():
    store = _store()
    logger = TelemetryLogger(store)
    logger.log_run("r1", "t1", "code_patch", [], result="escalated")
    assert store.run_event("r1").result == "escalated"


def test_logger_extracts_verifier_results_from_artifact():
    """Logger extracts full CheckResult dicts from VerificationArtifact."""
    store = _store()
    logger = TelemetryLogger(store)
    artifact = _verification_artifact([
        CheckResult(name="file_exists", passed=True, detail="found"),
        CheckResult(name="non_empty", passed=False, detail="was empty"),
    ])
    result = _phase_result("verifier", artifact=artifact)
    event = logger.log_phase("r1", "t1", "code_patch", result)
    assert len(event.verifier_results) == 2
    assert event.verifier_results[0] == {"name": "file_exists", "passed": True, "detail": "found"}
    assert event.verifier_results[1] == {"name": "non_empty", "passed": False, "detail": "was empty"}


# ---------------------------------------------------------------------------
# Focused tests: verifier result round-trip, querying, RunRecord alignment
# ---------------------------------------------------------------------------

def test_verifier_result_round_trip_pass_fail_detail_preserved():
    """name, passed, detail survive store write → read."""
    store = _store()
    checks = [
        {"name": "file_exists", "passed": True, "detail": "fix.py present"},
        {"name": "non_empty", "passed": True, "detail": "42 bytes"},
        {"name": "pytest_collect", "passed": False, "detail": "SyntaxError in fix.py"},
    ]
    e = PhaseEvent(
        run_id="r1", task_id="t1", workflow="code_patch",
        phase_name="verifier", verifier_results=checks,
    )
    store.record_phase(e)
    retrieved = store.phases_for_run("r1")[0]
    assert len(retrieved.verifier_results) == 3
    assert retrieved.verifier_results[0]["name"] == "file_exists"
    assert retrieved.verifier_results[0]["passed"] is True
    assert retrieved.verifier_results[0]["detail"] == "fix.py present"
    assert retrieved.verifier_results[2]["passed"] is False
    assert "SyntaxError" in retrieved.verifier_results[2]["detail"]


def test_stored_verifier_results_are_queryable_after_retrieval():
    """Verifier pass/fail can be determined from retrieved PhaseEvent."""
    store = _store()
    logger = TelemetryLogger(store)
    artifact = _verification_artifact([
        CheckResult(name="file_exists", passed=True, detail="ok"),
        CheckResult(name="pytest_collect", passed=False, detail="exit code 1"),
    ])
    result = _phase_result("verifier", success=False, artifact=artifact)
    logger.log_phase("r1", "t1", "code_patch", result)

    # Retrieve and query
    phases = store.phases_for_run("r1")
    verifier = next(p for p in phases if p.phase_name == "verifier")
    failed_checks = [c for c in verifier.verifier_results if not c["passed"]]
    assert len(failed_checks) == 1
    assert failed_checks[0]["name"] == "pytest_collect"
    assert "exit code 1" in failed_checks[0]["detail"]


def test_run_event_converts_to_run_record():
    """run_event_to_run_record produces a valid RunRecord from a RunEvent."""
    from backbonesdk.core.artifacts.run_record import RunRecord

    store = _store()
    logger = TelemetryLogger(store)
    results = [
        _phase_result("planner", elapsed=0.8),
        _phase_result("writer", elapsed=3.0),
    ]
    event = logger.log_run(
        "r1", "t1", "code_patch", results,
        route={"workflow": "code_patch", "model": "qwen3"},
        result="success",
    )

    record = run_event_to_run_record(event)
    assert isinstance(record, RunRecord)
    assert record.run_id == "r1"
    assert record.task_id == "t1"
    assert record.workflow == WorkflowType.code_patch
    assert record.result == RunResult.success
    # route and timing carry the same data as the RunEvent
    assert record.route == {"workflow": "code_patch", "model": "qwen3"}
    assert record.timing["planner"] == pytest.approx(0.8)
    assert record.timing["writer"] == pytest.approx(3.0)


# ---------------------------------------------------------------------------
# End-to-end: completed run can be inspected after execution
# ---------------------------------------------------------------------------

def test_completed_run_fully_inspectable():
    """Simulate a 4-phase code_patch run; assert every field is queryable."""
    store = _store()
    logger = TelemetryLogger(store)
    run_id = "run-e2e-1"
    task_id = "task-e2e-1"
    workflow = "code_patch"
    route = {"workflow": workflow, "model": "qwen3-coder"}

    phases = [
        ("planner",  True,  0.8, 0, None, "qwen3"),
        ("writer",   True,  3.1, 1, None, "qwen3-coder"),
        ("reviewer", True,  0.9, 0, None, "qwen3"),
        ("verifier", True,  0.4, 0, None, ""),
    ]

    results: list[PhaseResult] = []
    for phase_name, success, elapsed, retries, error, model in phases:
        pr = _phase_result(phase_name, success=success, elapsed=elapsed,
                           retries=retries, error=error)
        results.append(pr)
        logger.log_phase(run_id, task_id, workflow, pr, model_name=model)

    logger.log_run(run_id, task_id, workflow, results, route=route, result="success")

    run = store.run_event(run_id)
    assert run is not None
    assert run.result == "success"
    assert run.route == route
    assert run.total_elapsed_seconds == pytest.approx(0.8 + 3.1 + 0.9 + 0.4)
    assert run.phase_timings["writer"] == pytest.approx(3.1)

    phase_events = store.phases_for_run(run_id)
    assert len(phase_events) == 4
    assert [p.phase_name for p in phase_events] == [
        "planner", "writer", "reviewer", "verifier"
    ]
    writer_event = next(p for p in phase_events if p.phase_name == "writer")
    assert writer_event.retries == 1
    assert writer_event.model_name == "qwen3-coder"


def test_route_and_timing_are_queryable():
    """Route decisions and per-phase timings are independently queryable."""
    store = _store()
    logger = TelemetryLogger(store)

    results = [
        _phase_result("planner", elapsed=1.0),
        _phase_result("writer",  elapsed=5.0),
    ]
    for r in results:
        logger.log_phase("r1", "t1", "code_patch", r)
    logger.log_run(
        "r1", "t1", "code_patch", results,
        route={"model": "qwen3", "reason": "rule:task_type=code_patch"},
        result="success",
    )

    run = store.run_event("r1")
    assert run.route["reason"] == "rule:task_type=code_patch"

    phases = store.phases_for_run("r1")
    timings = {p.phase_name: p.elapsed_seconds for p in phases}
    assert timings["planner"] == pytest.approx(1.0)
    assert timings["writer"] == pytest.approx(5.0)

    # phase_timings on the run event is also queryable
    assert run.phase_timings["planner"] == pytest.approx(1.0)
    assert run.phase_timings["writer"] == pytest.approx(5.0)


def test_phase_events_stored_with_enough_structure_for_evaluation():
    """Each phase event carries all fields needed for later reporting."""
    store = _store()
    e = PhaseEvent(
        run_id="r1", task_id="t1", workflow="code_patch",
        phase_name="verifier",
        model_name="",
        success=False,
        elapsed_seconds=0.3,
        retries=0,
        error="file missing",
        verifier_results=[
            {"name": "file_exists", "passed": False, "detail": "fix.py not found"},
            {"name": "non_empty", "passed": True, "detail": ""},
        ],
        escalation_triggers=["verifier_failed"],
        human_intervention=False,
    )
    store.record_phase(e)
    retrieved = store.phases_for_run("r1")[0]
    assert retrieved.run_id == "r1"
    assert retrieved.task_id == "t1"
    assert retrieved.workflow == "code_patch"
    assert retrieved.phase_name == "verifier"
    assert retrieved.success is False
    assert retrieved.elapsed_seconds == pytest.approx(0.3)
    assert retrieved.error == "file missing"
    assert retrieved.verifier_results[0] == {
        "name": "file_exists", "passed": False, "detail": "fix.py not found"
    }
    assert retrieved.escalation_triggers == ["verifier_failed"]
    assert retrieved.human_intervention is False
    assert retrieved.recorded_at > 0
