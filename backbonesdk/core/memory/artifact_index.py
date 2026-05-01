"""Artifact index — typed lookup over a collection of phase artifacts.

Allows later phases to retrieve specific prior artifacts without scanning
or replaying the full phase history.
"""

from __future__ import annotations

from backbonesdk.core.artifacts.base import BaseArtifact
from backbonesdk.core.enums import PhaseLabel


class ArtifactIndex:
    """In-memory index of BaseArtifact instances, queryable by phase and task.

    Usage::

        index = ArtifactIndex()
        index.add(plan_artifact)
        index.add(work_artifact)

        plan = index.latest("plan")          # most recent plan artifact
        all_plans = index.all_for_phase("plan")
    """

    def __init__(self) -> None:
        self._artifacts: list[BaseArtifact] = []

    # ------------------------------------------------------------------
    # Mutations
    # ------------------------------------------------------------------

    def add(self, artifact: BaseArtifact) -> None:
        """Append an artifact to the index."""
        self._artifacts.append(artifact)

    def add_all(self, artifacts: list[BaseArtifact]) -> None:
        """Append multiple artifacts."""
        self._artifacts.extend(artifacts)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def latest(self, phase_label: str) -> BaseArtifact | None:
        """Return the most recently added artifact for the given phase label."""
        for artifact in reversed(self._artifacts):
            if artifact.phase.value == phase_label:
                return artifact
        return None

    def all_for_phase(self, phase_label: str) -> list[BaseArtifact]:
        """Return all artifacts for a phase label, oldest first."""
        return [a for a in self._artifacts if a.phase.value == phase_label]

    def all_for_task(self, task_id: str) -> list[BaseArtifact]:
        """Return all artifacts for a task_id, oldest first."""
        return [a for a in self._artifacts if a.task_id == task_id]

    def all(self) -> list[BaseArtifact]:
        """Return all indexed artifacts, oldest first."""
        return list(self._artifacts)

    def phases_present(self) -> list[str]:
        """Return the distinct phase labels present in the index, in insertion order."""
        seen: list[str] = []
        for a in self._artifacts:
            if a.phase.value not in seen:
                seen.append(a.phase.value)
        return seen

    def __len__(self) -> int:
        return len(self._artifacts)
