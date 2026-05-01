"""Tests for the workflow engine base (Phase 6)."""

import pytest
from pathlib import Path

from backbonesdk.core.artifacts.base import BaseArtifact
from backbonesdk.core.artifacts.task import TaskRequest
from backbonesdk.core.enums import PhaseLabel, WorkflowType
from backbonesdk.core.workflows import AbstractPhase, AbstractWorkflow, PhaseContext, PhaseResult, WorkflowRunner


# ---------------------------------------------------------------------------
# Helpers — minimal concrete artifacts and phases for testing
# ---------------------------------------------------------------------------

class StubArtifact(BaseArtifact):
    """Minimal artifact used in tests."""
    value: str = ""


def _task(task_id: str = "t1") -> TaskRequest:
    return TaskRequest(
        task_id=task_id,
        workflow=WorkflowType.code_patch,
        repo_path=Path("/tmp/repo"),
        user_goal="do something",
    )


class SuccessPhase:
    """Always succeeds, emits a StubArtifact."""

    def __init__(self, name: str, phase_label: PhaseLabel, value: str = "ok") -> None:
        self.name = name
        self.max_retries = 0
        self._phase_label = phase_label
        self._value = value

    def run(self, ctx: PhaseContext) -> BaseArtifact:
        return StubArtifact(task_id=ctx.task.task_id, phase=self._phase_label, value=self._value)


class FailPhase:
    """Always raises RuntimeError."""

    def __init__(self, name: str, error_msg: str = "boom") -> None:
        self.name = name
        self.max_retries = 0
        self._error_msg = error_msg

    def run(self, ctx: PhaseContext) -> BaseArtifact:
        raise RuntimeError(self._error_msg)


class FlakyPhase:
    """Fails on the first N calls, then succeeds."""

    def __init__(self, name: str, fail_count: int, max_retries: int) -> None:
        self.name = name
        self.max_retries = max_retries
        self._fail_count = fail_count
        self._calls = 0

    def run(self, ctx: PhaseContext) -> BaseArtifact:
        self._calls += 1
        if self._calls <= self._fail_count:
            raise RuntimeError(f"transient failure #{self._calls}")
        return StubArtifact(task_id=ctx.task.task_id, phase=PhaseLabel.work, value="recovered")


# ---------------------------------------------------------------------------
# PhaseContext
# ---------------------------------------------------------------------------

def test_phase_context_starts_empty():
    ctx = PhaseContext(task=_task())
    assert ctx.artifacts == []
    assert ctx.local == {}


def test_phase_context_latest_artifact_none_when_empty():
    ctx = PhaseContext(task=_task())
    assert ctx.latest_artifact() is None


def test_phase_context_latest_artifact_returns_last():
    ctx = PhaseContext(task=_task())
    a1 = StubArtifact(task_id="t1", phase=PhaseLabel.plan, value="first")
    a2 = StubArtifact(task_id="t1", phase=PhaseLabel.work, value="second")
    ctx.artifacts.extend([a1, a2])
    assert ctx.latest_artifact() is a2


def test_phase_context_latest_artifact_filtered_by_phase():
    ctx = PhaseContext(task=_task())
    a1 = StubArtifact(task_id="t1", phase=PhaseLabel.plan, value="plan")
    a2 = StubArtifact(task_id="t1", phase=PhaseLabel.work, value="work")
    ctx.artifacts.extend([a1, a2])
    assert ctx.latest_artifact("plan") is a1
    assert ctx.latest_artifact("work") is a2


def test_phase_context_latest_artifact_filter_no_match():
    ctx = PhaseContext(task=_task())
    ctx.artifacts.append(StubArtifact(task_id="t1", phase=PhaseLabel.plan, value="x"))
    assert ctx.latest_artifact("verification") is None


# ---------------------------------------------------------------------------
# AbstractPhase structural check
# ---------------------------------------------------------------------------

def test_success_phase_is_abstract_phase():
    phase = SuccessPhase("p", PhaseLabel.plan)
    assert isinstance(phase, AbstractPhase)


def test_fail_phase_is_abstract_phase():
    assert isinstance(FailPhase("p"), AbstractPhase)


# ---------------------------------------------------------------------------
# WorkflowRunner — sequencing
# ---------------------------------------------------------------------------

def test_runner_single_phase_success():
    runner = WorkflowRunner([SuccessPhase("planner", PhaseLabel.plan, "plan-out")])
    results = runner.run(_task())
    assert len(results) == 1
    r = results[0]
    assert r.success is True
    assert r.phase_name == "planner"
    assert r.artifact is not None
    assert isinstance(r.artifact, StubArtifact)
    assert r.artifact.value == "plan-out"
    assert r.error is None
    assert r.retries == 0
    assert r.elapsed_seconds >= 0


def test_runner_two_phases_in_order():
    phases = [
        SuccessPhase("planner", PhaseLabel.plan, "plan"),
        SuccessPhase("writer", PhaseLabel.work, "work"),
    ]
    results = WorkflowRunner(phases).run(_task())
    assert [r.phase_name for r in results] == ["planner", "writer"]
    assert all(r.success for r in results)


def test_runner_artifact_passed_between_phases():
    """Later phases can read artifacts emitted by earlier phases."""

    class ReadsPlanPhase:
        name = "writer"
        max_retries = 0

        def run(self, ctx: PhaseContext) -> BaseArtifact:
            plan = ctx.latest_artifact("plan")
            assert plan is not None, "expected plan artifact"
            assert isinstance(plan, StubArtifact)
            return StubArtifact(task_id=ctx.task.task_id, phase=PhaseLabel.work, value=f"based-on:{plan.value}")

    phases = [SuccessPhase("planner", PhaseLabel.plan, "my-plan"), ReadsPlanPhase()]
    results = WorkflowRunner(phases).run(_task())
    writer_result = results[1]
    assert writer_result.success
    assert writer_result.artifact.value == "based-on:my-plan"


def test_runner_phase_local_context_cleared_between_phases():
    """local dict must be empty at the start of each phase."""

    seen_locals: list[dict] = []

    class LocalObserverPhase:
        def __init__(self, name: str) -> None:
            self.name = name
            self.max_retries = 0

        def run(self, ctx: PhaseContext) -> BaseArtifact:
            seen_locals.append(dict(ctx.local))
            ctx.local["key"] = "value"
            return StubArtifact(task_id=ctx.task.task_id, phase=PhaseLabel.plan)

    WorkflowRunner([LocalObserverPhase("a"), LocalObserverPhase("b")]).run(_task())
    assert seen_locals[0] == {}
    assert seen_locals[1] == {}


# ---------------------------------------------------------------------------
# WorkflowRunner — failure handling
# ---------------------------------------------------------------------------

def test_runner_failure_recorded_continues_by_default():
    phases = [
        FailPhase("planner", "plan failed"),
        SuccessPhase("writer", PhaseLabel.work),
    ]
    results = WorkflowRunner(phases).run(_task())
    assert results[0].success is False
    assert results[0].error == "plan failed"
    assert results[0].artifact is None
    assert results[1].success is True


def test_runner_abort_on_failure_stops_early():
    phases = [
        FailPhase("planner"),
        SuccessPhase("writer", PhaseLabel.work),
    ]
    results = WorkflowRunner(phases, abort_on_failure=True).run(_task())
    assert len(results) == 1
    assert results[0].success is False


def test_runner_failure_does_not_add_artifact_to_context():
    """A failed phase must not append None to context.artifacts."""

    class ChecksNoNoneArtifact:
        name = "writer"
        max_retries = 0

        def run(self, ctx: PhaseContext) -> BaseArtifact:
            assert None not in ctx.artifacts
            return StubArtifact(task_id=ctx.task.task_id, phase=PhaseLabel.work)

    phases = [FailPhase("planner"), ChecksNoNoneArtifact()]
    results = WorkflowRunner(phases).run(_task())
    assert results[1].success is True


# ---------------------------------------------------------------------------
# WorkflowRunner — retry logic
# ---------------------------------------------------------------------------

def test_runner_retries_on_transient_failure():
    phase = FlakyPhase("flaky", fail_count=1, max_retries=1)
    results = WorkflowRunner([phase]).run(_task())
    assert results[0].success is True
    assert results[0].retries == 1


def test_runner_exhausts_retries_and_records_failure():
    phase = FlakyPhase("flaky", fail_count=5, max_retries=2)
    results = WorkflowRunner([phase]).run(_task())
    assert results[0].success is False
    assert results[0].retries == 2
    assert results[0].error is not None


def test_runner_no_retry_when_max_retries_zero():
    phase = FailPhase("no-retry")
    phase.max_retries = 0
    results = WorkflowRunner([phase]).run(_task())
    assert results[0].retries == 0
    assert results[0].success is False


# ---------------------------------------------------------------------------
# PhaseResult
# ---------------------------------------------------------------------------

def test_phase_result_timing_is_non_negative():
    runner = WorkflowRunner([SuccessPhase("p", PhaseLabel.plan)])
    results = runner.run(_task())
    assert results[0].elapsed_seconds >= 0.0


def test_phase_result_error_none_on_success():
    runner = WorkflowRunner([SuccessPhase("p", PhaseLabel.plan)])
    results = runner.run(_task())
    assert results[0].error is None


def test_phase_result_elapsed_covers_retries():
    """elapsed_seconds is measured from before the first attempt."""
    phase = FlakyPhase("flaky", fail_count=1, max_retries=1)
    results = WorkflowRunner([phase]).run(_task())
    assert results[0].success is True
    assert results[0].retries == 1
    assert results[0].elapsed_seconds >= 0.0


# ---------------------------------------------------------------------------
# AbstractWorkflow
# ---------------------------------------------------------------------------

class StubWorkflow(AbstractWorkflow):
    """Minimal concrete workflow for testing."""

    def __init__(self, phases: list) -> None:
        self._phase_list = phases

    def build_phases(self, task: TaskRequest) -> list[AbstractPhase]:
        return self._phase_list


def test_abstract_workflow_run_delegates_to_runner():
    wf = StubWorkflow([SuccessPhase("planner", PhaseLabel.plan, "done")])
    results = wf.run(_task())
    assert len(results) == 1
    assert results[0].success is True
    assert results[0].phase_name == "planner"


def test_abstract_workflow_multi_phase_sequence():
    wf = StubWorkflow([
        SuccessPhase("planner", PhaseLabel.plan),
        SuccessPhase("writer", PhaseLabel.work),
    ])
    results = wf.run(_task())
    assert [r.phase_name for r in results] == ["planner", "writer"]
    assert all(r.success for r in results)


def test_abstract_workflow_abort_on_failure_default():
    """AbstractWorkflow defaults abort_on_failure=True."""
    wf = StubWorkflow([FailPhase("planner"), SuccessPhase("writer", PhaseLabel.work)])
    results = wf.run(_task())
    assert len(results) == 1
    assert results[0].success is False


def test_abstract_workflow_cannot_instantiate_directly():
    with pytest.raises(TypeError):
        AbstractWorkflow()  # type: ignore[abstract]
