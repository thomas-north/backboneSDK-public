from pydantic import BaseModel, Field

from backbonesdk.core.artifacts.base import BaseArtifact, Confidence
from backbonesdk.core.enums import PhaseLabel


class EditRecord(BaseModel):
    path: str
    old_content: str | None = None
    new_content: str


class WorkArtifact(BaseArtifact):
    phase: PhaseLabel = PhaseLabel.work
    edits: list[EditRecord] = Field(default_factory=list)
    commands_run: list[str] = Field(default_factory=list)
    open_issues: list[str] = Field(default_factory=list)
    self_assessed_confidence: Confidence
