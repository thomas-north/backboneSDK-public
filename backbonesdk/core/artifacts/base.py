from typing import Annotated

from pydantic import BaseModel, Field

from backbonesdk.core.enums import PhaseLabel

# Shared bounded confidence type used by any artifact that self-reports confidence.
Confidence = Annotated[float, Field(ge=0.0, le=1.0)]


class BaseArtifact(BaseModel):
    """Shared base for all phase artifacts. Enforces typed task_id and phase."""

    task_id: str
    phase: PhaseLabel
