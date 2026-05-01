from pathlib import Path

from backbonesdk.core.artifacts.plan import PlanArtifact
from backbonesdk.core.artifacts.review import ReviewArtifact
from backbonesdk.core.artifacts.task import TaskRequest
from backbonesdk.core.artifacts.verification import VerificationArtifact
from backbonesdk.core.artifacts.work import WorkArtifact
from backbonesdk.core.enums import ApprovalStatus, PhaseLabel, VerificationStatus, WorkflowType
from backbonesdk.core.workflows.base import WorkflowRunner
from backbonesdk.core.workflows.code_patch import PlannerPhase, ReviewerPhase, VerifierPhase, WriterPhase


def _task(repo: Path) -> TaskRequest:
    return TaskRequest(
        task_id="seq-1",
        workflow=WorkflowType.code_patch,
        repo_path=repo,
        user_goal="apply the requested patch",
        context={
            "target_files": ["src/app.py"],
            "edits": [{"path": "src/app.py", "content": "answer = 42\n"}],
        },
    )


def test_code_patch_phases_run_in_sequence(tmp_path):
    task = _task(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("answer = 0\n")

    results = WorkflowRunner(
        [PlannerPhase(), WriterPhase(), ReviewerPhase(), VerifierPhase()]
    ).run(task)

    assert [result.phase_name for result in results] == [
        "planner",
        "writer",
        "reviewer",
        "verifier",
    ]
    assert all(result.success for result in results)

    plan = results[0].artifact
    work = results[1].artifact
    review = results[2].artifact
    verification = results[3].artifact

    assert isinstance(plan, PlanArtifact)
    assert isinstance(work, WorkArtifact)
    assert isinstance(review, ReviewArtifact)
    assert isinstance(verification, VerificationArtifact)
    assert plan.target_files == ["src/app.py"]
    assert work.edits[0].path == "src/app.py"
    assert review.approval == ApprovalStatus.approved
    assert verification.final_status == VerificationStatus.passed
    assert any(check.name == "pytest_collect:src/app.py" for check in verification.checks)
    assert all(check.passed for check in verification.checks)

