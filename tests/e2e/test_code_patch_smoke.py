from backbonesdk.core.artifacts.verification import VerificationArtifact
from backbonesdk.core.artifacts.work import WorkArtifact
from backbonesdk.core.artifacts.task import TaskRequest
from backbonesdk.core.enums import VerificationStatus, WorkflowType
from backbonesdk.core.workflows.code_patch import CodePatchWorkflow


def test_simple_code_patch_smoke_run(tmp_path):
    repo = tmp_path / "fixture_repo"
    repo.mkdir()
    (repo / "src").mkdir()
    (repo / "src" / "math_utils.py").write_text("def add(a, b):\n    return a + b\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_math_utils.py").write_text(
        "from src.math_utils import add\n\n\n"
        "def test_add():\n"
        "    assert add(2, 3) == 5\n"
    )

    task = TaskRequest(
        task_id="smoke-1",
        workflow=WorkflowType.code_patch,
        repo_path=repo,
        user_goal="change the implementation to the supplied bounded edit",
        context={
            "target_files": ["src/math_utils.py"],
            "edits": [
                {
                    "path": "src/math_utils.py",
                    "content": "def add(a, b):\n    return a + b + 0\n",
                }
            ],
        },
    )

    results = CodePatchWorkflow().run(task)

    assert [result.phase_name for result in results] == [
        "planner",
        "writer",
        "reviewer",
        "verifier",
    ]
    assert all(result.success for result in results), [result.error for result in results]

    work = results[1].artifact
    verification = results[3].artifact
    assert isinstance(work, WorkArtifact)
    assert isinstance(verification, VerificationArtifact)
    assert verification.final_status == VerificationStatus.passed
    assert (repo / "src" / "math_utils.py").read_text() == (
        "def add(a, b):\n    return a + b + 0\n"
    )
    assert any(check.name == "pytest_collect:src/math_utils.py" for check in verification.checks)
