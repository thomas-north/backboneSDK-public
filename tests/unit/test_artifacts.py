import pytest
from pydantic import ValidationError

from backbonesdk.core.artifacts import (
    CheckResult,
    EditRecord,
    PlanArtifact,
    ReviewArtifact,
    RunRecord,
    TaskRequest,
    VerificationArtifact,
    WorkArtifact,
)
from backbonesdk.core.enums import (
    ApprovalStatus,
    PhaseLabel,
    RunResult,
    VerificationStatus,
    WorkflowType,
)


# --- TaskRequest ---

def test_task_request_valid():
    t = TaskRequest(
        task_id="t1",
        workflow=WorkflowType.code_patch,
        repo_path="/tmp/repo",
        user_goal="Fix the failing test",
    )
    assert t.task_id == "t1"
    assert t.constraints == []
    assert t.context == {}


def test_task_request_missing_required():
    with pytest.raises(ValidationError):
        TaskRequest(task_id="t1", workflow=WorkflowType.code_patch)  # missing repo_path, user_goal


# --- PlanArtifact ---

def test_plan_artifact_valid():
    p = PlanArtifact(
        task_id="t1",
        summary="Edit foo.py",
        steps=["Read foo.py", "Fix bug"],
        confidence=0.9,
    )
    assert p.phase == PhaseLabel.plan
    assert p.target_files == []


def test_plan_artifact_confidence_out_of_range():
    with pytest.raises(ValidationError):
        PlanArtifact(task_id="t1", summary="x", steps=[], confidence=1.5)


def test_plan_artifact_invalid_phase_label():
    with pytest.raises(ValidationError):
        PlanArtifact(task_id="t1", summary="x", steps=[], confidence=0.5, phase="banana")


def test_plan_artifact_hunter_metadata_is_optional():
    artifact = PlanArtifact(task_id="t1", summary="x", steps=[], confidence=0.5)
    assert artifact.hunter_metadata is None


def test_plan_artifact_accepts_context_window_metadata():
    from backbonesdk.core.artifacts.plan import ContextWindowMetadata
    hm = ContextWindowMetadata(
        active_signpost_names=["routing"],
        selected_paths=["src/router.py"],
        candidate_count=8,
        narrowed_count=1,
    )
    artifact = PlanArtifact(
        task_id="t1", summary="x", steps=[], confidence=0.5,
        hunter_metadata=hm,
    )
    assert artifact.hunter_metadata is not None
    assert artifact.hunter_metadata.active_signpost_names == ["routing"]
    assert artifact.hunter_metadata.candidate_count == 8


def test_context_window_metadata_defaults():
    from backbonesdk.core.artifacts.plan import ContextWindowMetadata
    hm = ContextWindowMetadata()
    assert hm.active_signpost_names == []
    assert hm.selected_paths == []
    assert hm.candidate_count == 0
    assert hm.narrowed_count == 0


# --- WorkArtifact ---

def test_work_artifact_valid():
    w = WorkArtifact(
        task_id="t1",
        edits=[EditRecord(path="foo.py", new_content="print('fixed')")],
        commands_run=["pytest -q"],
        self_assessed_confidence=0.8,
    )
    assert w.phase == PhaseLabel.work
    assert w.edits[0].old_content is None


def test_work_artifact_missing_confidence():
    with pytest.raises(ValidationError):
        WorkArtifact(task_id="t1")


def test_work_artifact_confidence_out_of_range():
    with pytest.raises(ValidationError):
        WorkArtifact(task_id="t1", self_assessed_confidence=1.1)


# --- ReviewArtifact ---

def test_review_artifact_approved():
    r = ReviewArtifact(
        task_id="t1",
        approval=ApprovalStatus.approved,
    )
    assert r.issues_found == []
    assert r.required_followups == []


def test_review_artifact_invalid_approval():
    with pytest.raises(ValidationError):
        ReviewArtifact(task_id="t1", approval="maybe")


# --- VerificationArtifact ---

def test_verification_artifact_passed():
    v = VerificationArtifact(
        task_id="t1",
        checks=[CheckResult(name="pytest", passed=True, detail="3 passed")],
        final_status=VerificationStatus.passed,
        escalation_required=False,
    )
    assert v.phase == PhaseLabel.verification
    assert v.checks[0].passed is True


def test_verification_artifact_missing_status():
    with pytest.raises(ValidationError):
        VerificationArtifact(task_id="t1", escalation_required=False)


def test_verification_artifact_passed_with_escalation_required():
    with pytest.raises(ValidationError, match="escalation_required cannot be True"):
        VerificationArtifact(
            task_id="t1",
            final_status=VerificationStatus.passed,
            escalation_required=True,
        )


def test_verification_artifact_failed_with_escalation_allowed():
    # failed + escalation_required=True is valid
    v = VerificationArtifact(
        task_id="t1",
        final_status=VerificationStatus.failed,
        escalation_required=True,
    )
    assert v.escalation_required is True


# --- RunRecord ---

def test_run_record_valid():
    r = RunRecord(
        run_id="run-1",
        task_id="t1",
        workflow=WorkflowType.code_patch,
        route={"writer": "qwen3-coder"},
        timing={"plan": 1.2, "work": 4.5},
        result=RunResult.success,
    )
    assert r.run_id == "run-1"


def test_run_record_missing_result():
    with pytest.raises(ValidationError):
        RunRecord(run_id="r1", task_id="t1", workflow=WorkflowType.code_patch)
