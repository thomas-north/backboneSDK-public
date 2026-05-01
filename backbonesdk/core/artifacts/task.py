from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from backbonesdk.core.enums import WorkflowType


class TaskRequest(BaseModel):
    task_id: str
    workflow: WorkflowType
    repo_path: Path
    user_goal: str
    constraints: list[str] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)
