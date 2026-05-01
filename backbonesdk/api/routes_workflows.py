from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from backbonesdk.core.artifacts.task import TaskRequest
from backbonesdk.core.enums import WorkflowType

router = APIRouter(prefix="/workflows", tags=["workflows"])


class WorkflowInfo(BaseModel):
    name: str
    description: str


class CodePatchTaskRequest(TaskRequest):
    """TaskRequest with workflow fixed to code_patch and unknown fields rejected."""

    model_config = ConfigDict(extra="forbid")
    workflow: WorkflowType = WorkflowType.code_patch


class TaskAccepted(BaseModel):
    task_id: str
    workflow: WorkflowType
    status: str
    message: str


@router.get("", response_model=list[WorkflowInfo])
def list_workflows() -> list[WorkflowInfo]:
    """List available workflows."""
    return [
        WorkflowInfo(
            name="code_patch",
            description="Plan, write, review, and verify a code change.",
        )
    ]


@router.post("/code_patch", response_model=TaskAccepted)
def submit_code_patch(request: CodePatchTaskRequest) -> TaskAccepted:
    """Submit a code_patch task. Workflow execution wired in Phase 7."""
    return TaskAccepted(
        task_id=request.task_id,
        workflow=request.workflow,
        status="accepted",
        message="Task accepted. Workflow execution not yet implemented (Phase 7).",
    )
