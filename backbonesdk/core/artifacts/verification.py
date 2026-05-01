from pydantic import BaseModel, Field, model_validator

from backbonesdk.core.artifacts.base import BaseArtifact
from backbonesdk.core.enums import PhaseLabel, VerificationStatus


class CheckResult(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class VerificationArtifact(BaseArtifact):
    phase: PhaseLabel = PhaseLabel.verification
    checks: list[CheckResult] = Field(default_factory=list)
    final_status: VerificationStatus
    escalation_required: bool

    @model_validator(mode="after")
    def no_contradictory_state(self) -> "VerificationArtifact":
        if self.final_status == VerificationStatus.passed and self.escalation_required:
            raise ValueError(
                "escalation_required cannot be True when final_status is 'passed'"
            )
        return self
