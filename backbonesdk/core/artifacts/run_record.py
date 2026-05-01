from pydantic import BaseModel, Field

from backbonesdk.core.enums import RunResult, WorkflowType


class RunRecord(BaseModel):
    run_id: str
    task_id: str
    workflow: WorkflowType
    route: dict[str, str] = Field(default_factory=dict)
    timing: dict[str, float] = Field(default_factory=dict)
    result: RunResult
