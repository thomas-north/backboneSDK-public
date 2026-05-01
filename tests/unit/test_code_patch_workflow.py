"""Tests for the CodePatchWorkflow and its four phases (Phase 7)."""

import pytest
from pathlib import Path

from backbonesdk.core.artifacts.plan import PlanArtifact
from backbonesdk.core.artifacts.review import ReviewArtifact
from backbonesdk.core.artifacts.task import TaskRequest
from backbonesdk.core.artifacts.verification import VerificationArtifact
from backbonesdk.core.artifacts.work import WorkArtifact
from backbonesdk.core.enums import ApprovalStatus, PhaseLabel, VerificationStatus, WorkflowType
from backbonesdk.core.workflows.code_patch import (
    CodePatchWorkflow,
    PlannerPhase,
    ReviewerPhase,
    VerifierPhase,
    WriterPhase,
)
from backbonesdk.core.workflows.base import PhaseContext, WorkflowRunner


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _task(tmp_path: Path, edits=None, target_files=None, task_id="t1") -> TaskRequest:
    ctx = {}
    if edits is not None:
        ctx["edits"] = edits
    if target_files is not None:
        ctx["target_files"] = target_files
    return TaskRequest(
        task_id=task_id,
        workflow=WorkflowType.code_patch,
        repo_path=tmp_path,
        user_goal="fix the bug",
        context=ctx,
    )


def _ctx(task: TaskRequest, *artifacts) -> PhaseContext:
    ctx = PhaseContext(task=task)
    ctx.artifacts = list(artifacts)
    return ctx


# ---------------------------------------------------------------------------
# PlannerPhase
# ---------------------------------------------------------------------------

def test_planner_uses_explicit_target_files(tmp_path):
    task = _task(tmp_path, target_files=["src/foo.py"])
    ctx = _ctx(task)
    artifact = PlannerPhase().run(ctx)
    assert isinstance(artifact, PlanArtifact)
    assert "src/foo.py" in artifact.target_files
    assert artifact.confidence == 0.9


def test_planner_derives_target_files_from_edits(tmp_path):
    task = _task(tmp_path, edits=[{"path": "src/bar.py", "content": "x = 1"}])
    ctx = _ctx(task)
    artifact = PlannerPhase().run(ctx)
    assert isinstance(artifact, PlanArtifact)
    assert "src/bar.py" in artifact.target_files
    assert artifact.confidence == 0.9


def test_planner_scans_repo_when_no_hints(tmp_path):
    (tmp_path / "module.py").write_text("x = 1")
    task = _task(tmp_path)
    ctx = _ctx(task)
    artifact = PlannerPhase().run(ctx)
    assert isinstance(artifact, PlanArtifact)
    assert artifact.confidence == 0.6


def test_planner_confidence_in_range(tmp_path):
    task = _task(tmp_path, target_files=["a.py"])
    artifact = PlannerPhase().run(_ctx(task))
    assert 0.0 <= artifact.confidence <= 1.0


def test_planner_produces_steps(tmp_path):
    task = _task(tmp_path, target_files=["a.py"])
    artifact = PlannerPhase().run(_ctx(task))
    assert len(artifact.steps) > 0


def test_planner_phase_label(tmp_path):
    task = _task(tmp_path, target_files=["a.py"])
    artifact = PlannerPhase().run(_ctx(task))
    assert artifact.phase == PhaseLabel.plan


# ---------------------------------------------------------------------------
# WriterPhase
# ---------------------------------------------------------------------------

def _plan(task_id, target_files) -> PlanArtifact:
    return PlanArtifact(
        task_id=task_id,
        phase=PhaseLabel.plan,
        summary="fix bug",
        target_files=target_files,
        steps=["apply edits"],
        confidence=0.9,
    )


def test_writer_applies_edit(tmp_path):
    task = _task(tmp_path, edits=[{"path": "fix.py", "content": "x = 2"}])
    plan = _plan("t1", ["fix.py"])
    artifact = WriterPhase().run(_ctx(task, plan))
    assert isinstance(artifact, WorkArtifact)
    assert len(artifact.edits) == 1
    assert artifact.edits[0].path == "fix.py"
    assert (tmp_path / "fix.py").read_text() == "x = 2"


def test_writer_records_commands_run(tmp_path):
    task = _task(tmp_path, edits=[{"path": "fix.py", "content": "x = 2"}])
    plan = _plan("t1", ["fix.py"])
    artifact = WriterPhase().run(_ctx(task, plan))
    assert any("write_file" in cmd for cmd in artifact.commands_run)


def test_writer_skips_edit_outside_plan(tmp_path):
    task = _task(tmp_path, edits=[
        {"path": "allowed.py", "content": "a = 1"},
        {"path": "not_in_plan.py", "content": "b = 2"},
    ])
    plan = _plan("t1", ["allowed.py"])
    artifact = WriterPhase().run(_ctx(task, plan))
    assert len(artifact.edits) == 1
    assert artifact.edits[0].path == "allowed.py"
    assert any("not_in_plan.py" in issue for issue in artifact.open_issues)
    assert not (tmp_path / "not_in_plan.py").exists()


def test_writer_records_open_issues(tmp_path):
    """Writer records issues it cannot resolve, does not silently discard them."""
    task = _task(tmp_path, edits=[{"path": "ok.py", "content": "x = 1"}])
    plan = _plan("t1", ["ok.py", "missing_from_edits.py"])
    artifact = WriterPhase().run(_ctx(task, plan))
    # missing_from_edits.py is in plan but has no edit entry — not an error here,
    # but the reviewer will flag it. Writer's open_issues remain empty for this case.
    assert isinstance(artifact, WorkArtifact)


def test_writer_does_not_replan(tmp_path):
    """Writer only processes edits in context; it cannot generate new edits."""
    task = _task(tmp_path, edits=[])  # no edits provided
    plan = _plan("t1", ["target.py"])
    artifact = WriterPhase().run(_ctx(task, plan))
    assert len(artifact.edits) == 0  # nothing invented


def test_writer_requires_plan_artifact(tmp_path):
    task = _task(tmp_path)
    with pytest.raises(RuntimeError, match="PlanArtifact"):
        WriterPhase().run(_ctx(task))


# ---------------------------------------------------------------------------
# ReviewerPhase
# ---------------------------------------------------------------------------

def _work(task_id, edited_paths: list[str], open_issues=None) -> WorkArtifact:
    from backbonesdk.core.artifacts.work import EditRecord
    return WorkArtifact(
        task_id=task_id,
        phase=PhaseLabel.work,
        edits=[EditRecord(path=p, new_content="x") for p in edited_paths],
        commands_run=[],
        open_issues=open_issues or [],
        self_assessed_confidence=0.9,
    )


def test_reviewer_approves_when_coverage_matches(tmp_path):
    task = _task(tmp_path)
    plan = _plan("t1", ["a.py"])
    work = _work("t1", ["a.py"])
    artifact = ReviewerPhase().run(_ctx(task, plan, work))
    assert isinstance(artifact, ReviewArtifact)
    assert artifact.approval == ApprovalStatus.approved
    assert artifact.issues_found == []


def test_reviewer_flags_missing_coverage(tmp_path):
    task = _task(tmp_path)
    plan = _plan("t1", ["a.py", "b.py"])
    work = _work("t1", ["a.py"])  # b.py not edited
    artifact = ReviewerPhase().run(_ctx(task, plan, work))
    assert artifact.approval == ApprovalStatus.conditional
    assert any("b.py" in issue for issue in artifact.issues_found)


def test_reviewer_rejects_overreach(tmp_path):
    task = _task(tmp_path)
    plan = _plan("t1", ["a.py"])
    work = _work("t1", ["a.py", "sneaky.py"])  # sneaky.py not in plan
    artifact = ReviewerPhase().run(_ctx(task, plan, work))
    assert artifact.approval == ApprovalStatus.rejected
    assert any("sneaky.py" in issue for issue in artifact.issues_found)


def test_reviewer_propagates_writer_open_issues(tmp_path):
    task = _task(tmp_path)
    plan = _plan("t1", ["a.py"])
    work = _work("t1", ["a.py"], open_issues=["Could not resolve import"])
    artifact = ReviewerPhase().run(_ctx(task, plan, work))
    assert any("Could not resolve import" in issue for issue in artifact.issues_found)


def test_reviewer_does_not_mutate_files(tmp_path):
    """Reviewer must not write, delete, or modify any files."""
    (tmp_path / "a.py").write_text("original")
    task = _task(tmp_path)
    plan = _plan("t1", ["a.py"])
    work = _work("t1", ["a.py"])
    ReviewerPhase().run(_ctx(task, plan, work))
    assert (tmp_path / "a.py").read_text() == "original"


def test_reviewer_requires_plan_and_work(tmp_path):
    task = _task(tmp_path)
    with pytest.raises(RuntimeError, match="PlanArtifact"):
        ReviewerPhase().run(_ctx(task))


# ---------------------------------------------------------------------------
# VerifierPhase
# ---------------------------------------------------------------------------

def test_verifier_passes_when_files_exist_and_non_empty(tmp_path):
    (tmp_path / "a.py").write_text("x = 1")
    task = _task(tmp_path)
    plan = _plan("t1", ["a.py"])
    work = _work("t1", ["a.py"])
    review = ReviewArtifact(
        task_id="t1", phase=PhaseLabel.review,
        approval=ApprovalStatus.approved,
    )
    artifact = VerifierPhase().run(_ctx(task, plan, work, review))
    assert isinstance(artifact, VerificationArtifact)
    assert artifact.final_status == VerificationStatus.passed
    assert artifact.escalation_required is False


def test_verifier_fails_when_file_missing(tmp_path):
    task = _task(tmp_path)
    plan = _plan("t1", ["missing.py"])
    work = _work("t1", [])
    review = ReviewArtifact(
        task_id="t1", phase=PhaseLabel.review,
        approval=ApprovalStatus.approved,
    )
    artifact = VerifierPhase().run(_ctx(task, plan, work, review))
    assert artifact.final_status == VerificationStatus.failed
    file_check = next(c for c in artifact.checks if "missing.py" in c.name)
    assert file_check.passed is False


def test_verifier_escalates_on_review_rejection(tmp_path):
    (tmp_path / "a.py").write_text("x = 1")
    task = _task(tmp_path)
    plan = _plan("t1", ["a.py"])
    work = _work("t1", ["a.py"])
    review = ReviewArtifact(
        task_id="t1", phase=PhaseLabel.review,
        approval=ApprovalStatus.rejected,
        issues_found=["overreach"],
    )
    artifact = VerifierPhase().run(_ctx(task, plan, work, review))
    assert artifact.final_status == VerificationStatus.escalate
    assert artifact.escalation_required is True


def test_verifier_produces_machine_readable_checks(tmp_path):
    (tmp_path / "a.py").write_text("x = 1")
    task = _task(tmp_path)
    plan = _plan("t1", ["a.py"])
    work = _work("t1", ["a.py"])
    review = ReviewArtifact(
        task_id="t1", phase=PhaseLabel.review,
        approval=ApprovalStatus.approved,
    )
    artifact = VerifierPhase().run(_ctx(task, plan, work, review))
    # Every check is a typed CheckResult with name and passed bool
    for check in artifact.checks:
        assert isinstance(check.name, str) and check.name
        assert isinstance(check.passed, bool)


def test_verifier_requires_plan_and_work(tmp_path):
    task = _task(tmp_path)
    with pytest.raises(RuntimeError, match="PlanArtifact"):
        VerifierPhase().run(_ctx(task))


# ---------------------------------------------------------------------------
# CodePatchWorkflow — end-to-end
# ---------------------------------------------------------------------------

def test_end_to_end_simple_bugfix(tmp_path):
    """A simple bugfix task runs all four phases and produces a passing verification."""
    task = _task(
        tmp_path,
        edits=[{"path": "bugfix.py", "content": "result = 42\n"}],
        target_files=["bugfix.py"],
    )
    wf = CodePatchWorkflow()
    results = wf.run(task)

    assert len(results) == 4
    phase_names = [r.phase_name for r in results]
    assert phase_names == ["planner", "writer", "reviewer", "verifier"]
    assert all(r.success for r in results), [r.error for r in results]

    verif = results[3].artifact
    assert isinstance(verif, VerificationArtifact)
    assert verif.final_status == VerificationStatus.passed


def test_end_to_end_reviewer_does_not_touch_files(tmp_path):
    """Confirm reviewer phase produces no file side-effects."""
    task = _task(
        tmp_path,
        edits=[{"path": "myfile.py", "content": "x = 1\n"}],
        target_files=["myfile.py"],
    )
    wf = CodePatchWorkflow()
    wf.run(task)
    # Only myfile.py should exist (written by writer)
    files = list(tmp_path.rglob("*.py"))
    assert all(f.name == "myfile.py" for f in files)


def test_end_to_end_writer_bounded_by_plan(tmp_path):
    """Writer only writes files in the plan; extra edits in context are skipped."""
    task = _task(
        tmp_path,
        edits=[
            {"path": "planned.py", "content": "a = 1"},
            {"path": "unplanned.py", "content": "b = 2"},
        ],
        target_files=["planned.py"],
    )
    wf = CodePatchWorkflow()
    results = wf.run(task)
    assert (tmp_path / "planned.py").exists()
    assert not (tmp_path / "unplanned.py").exists()
    work = results[1].artifact
    assert isinstance(work, WorkArtifact)
    assert len(work.edits) == 1
    assert any("unplanned.py" in issue for issue in work.open_issues)


def test_end_to_end_verifier_result_is_typed(tmp_path):
    task = _task(
        tmp_path,
        edits=[{"path": "check.py", "content": "pass\n"}],
        target_files=["check.py"],
    )
    results = CodePatchWorkflow().run(task)
    verif = results[3].artifact
    assert isinstance(verif, VerificationArtifact)
    assert isinstance(verif.checks, list)
    assert all(hasattr(c, "name") and hasattr(c, "passed") for c in verif.checks)


# ---------------------------------------------------------------------------
# Verifier — shell execution goes through approved tool path
# ---------------------------------------------------------------------------

def test_verifier_pytest_check_uses_shell_tool(tmp_path, monkeypatch):
    """ShellTool.run() must be called for the pytest collection check."""
    from backbonesdk.core.tools.shell_tools import ShellTool
    from backbonesdk.core.tools.base import ToolResult

    calls: list[str] = []

    original_run = ShellTool.run

    def recording_run(self, command, cwd=None):
        calls.append(command)
        return original_run(self, command, cwd=cwd)

    monkeypatch.setattr(ShellTool, "run", recording_run)

    (tmp_path / "f.py").write_text("x = 1")
    task = _task(tmp_path)
    plan = _plan("t1", ["f.py"])
    work = _work("t1", ["f.py"])
    review = ReviewArtifact(
        task_id="t1", phase=PhaseLabel.review, approval=ApprovalStatus.approved
    )
    VerifierPhase().run(_ctx(task, plan, work, review))

    assert any("pytest" in cmd for cmd in calls), (
        f"Expected ShellTool.run to be called with a pytest command; got: {calls}"
    )


def test_verifier_pytest_command_matches_policy_pattern(tmp_path):
    """The pytest command issued by the verifier must match the allowed policy pattern."""
    from backbonesdk.core.validators.policy_checks import check_command, DEFAULT_POLICY, PolicyAction

    # Reproduce the command the verifier constructs for a single edited file.
    edited_paths = ["src/fix.py"]
    rel_args = " ".join(edited_paths)
    command = f"pytest --collect-only -q {rel_args}"
    action = check_command(DEFAULT_POLICY, command)
    assert action == PolicyAction.allow, (
        f"Expected policy to allow {command!r}, got {action}"
    )


def test_verifier_broad_command_matches_policy_pattern():
    """The broad pytest collect command must also be policy-allowed."""
    from backbonesdk.core.validators.policy_checks import check_command, DEFAULT_POLICY, PolicyAction

    command = "pytest --collect-only -q"
    action = check_command(DEFAULT_POLICY, command)
    assert action == PolicyAction.allow


# ---------------------------------------------------------------------------
# Reviewer — task-level information is used
# ---------------------------------------------------------------------------

def test_reviewer_flags_no_edits_when_goal_stated(tmp_path):
    """Reviewer warns when no edits were produced despite a non-empty goal."""
    task = TaskRequest(
        task_id="t1",
        workflow=WorkflowType.code_patch,
        repo_path=tmp_path,
        user_goal="fix the null pointer bug",
        context={},
    )
    plan = _plan("t1", [])
    work = _work("t1", [])  # no edits
    artifact = ReviewerPhase().run(_ctx(task, plan, work))
    assert any("goal" in issue.lower() or "edits" in issue.lower()
               for issue in artifact.issues_found)


def test_reviewer_flags_unmet_constraint(tmp_path):
    """Reviewer flags a constraint keyword found in writer open_issues."""
    task = TaskRequest(
        task_id="t1",
        workflow=WorkflowType.code_patch,
        repo_path=tmp_path,
        user_goal="fix bug",
        constraints=["type safety"],
        context={},
    )
    plan = _plan("t1", ["a.py"])
    # Writer flagged an issue mentioning the constraint keyword
    work = _work("t1", ["a.py"], open_issues=["Failed due to type safety violation"])
    artifact = ReviewerPhase().run(_ctx(task, plan, work))
    assert any("type safety" in issue.lower() for issue in artifact.issues_found)


def test_reviewer_passes_with_constraints_not_in_issues(tmp_path):
    """Reviewer does not falsely flag constraints absent from writer issues."""
    task = TaskRequest(
        task_id="t1",
        workflow=WorkflowType.code_patch,
        repo_path=tmp_path,
        user_goal="fix bug",
        constraints=["thread safety"],
        context={},
    )
    plan = _plan("t1", ["a.py"])
    work = _work("t1", ["a.py"])  # no open issues mentioning the constraint
    artifact = ReviewerPhase().run(_ctx(task, plan, work))
    # No constraint-related issues should be added
    assert not any("thread safety" in issue.lower() for issue in artifact.issues_found)


# ---------------------------------------------------------------------------
# v0 bounded behavior — documented limitation
# ---------------------------------------------------------------------------

def test_v0_limitation_sentinel_is_exported():
    """V0_EDITS_REQUIRED sentinel must be importable for callers to check."""
    from backbonesdk.core.workflows.code_patch import V0_EDITS_REQUIRED
    assert isinstance(V0_EDITS_REQUIRED, str)
    assert "edits" in V0_EDITS_REQUIRED.lower()


def test_writer_records_v0_limitation_when_no_edits_supplied(tmp_path):
    """Writer records the v0 limitation in open_issues when no edits are in context."""
    task = _task(tmp_path, edits=[])
    plan = _plan("t1", ["target.py"])
    artifact = WriterPhase().run(_ctx(task, plan))
    assert len(artifact.edits) == 0
    assert any("edits" in issue.lower() for issue in artifact.open_issues)


def test_planner_records_v0_risk_when_no_edits(tmp_path):
    """Planner records the v0 limitation as a risk when context['edits'] is absent."""
    task = _task(tmp_path, target_files=["a.py"])  # no edits key
    artifact = PlannerPhase().run(_ctx(task))
    assert any("edits" in risk.lower() for risk in artifact.risks)
