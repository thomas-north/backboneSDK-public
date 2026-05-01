from pydantic import BaseModel, Field

from backbonesdk.core.artifacts.base import BaseArtifact, Confidence
from backbonesdk.core.enums import PhaseLabel


class ContextWindowMetadata(BaseModel):
    """Lightweight capture of ContextWindow outputs stored in PlanArtifact.

    Populated by PlannerPhase when the context hunter runs in whole_fixture
    mode.  Carried through the artifact chain so the BenchmarkRunner can
    write a SignpostOutcomeEntry to the pattern memory store without re-running
    the hunter.
    """

    active_signpost_names: list[str] = Field(default_factory=list)
    selected_paths: list[str] = Field(default_factory=list)
    candidate_count: int = 0
    narrowed_count: int = 0


class PlanArtifact(BaseArtifact):
    phase: PhaseLabel = PhaseLabel.plan
    summary: str
    target_files: list[str] = Field(default_factory=list)
    steps: list[str]
    risks: list[str] = Field(default_factory=list)
    confidence: Confidence
    hunter_metadata: ContextWindowMetadata | None = None
