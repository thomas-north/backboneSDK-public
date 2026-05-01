from pydantic import Field

from backbonesdk.core.artifacts.base import BaseArtifact
from backbonesdk.core.enums import ApprovalStatus, PhaseLabel


class ReviewArtifact(BaseArtifact):
    phase: PhaseLabel = PhaseLabel.review
    issues_found: list[str] = Field(default_factory=list)
    required_followups: list[str] = Field(default_factory=list)
    approval: ApprovalStatus
