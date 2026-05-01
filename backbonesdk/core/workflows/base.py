"""Workflow engine base — generic phase sequencer and workflow contract.

Execution model
---------------
1. Caller builds a concrete AbstractWorkflow and calls its run() method.
2. WorkflowRunner executes each phase in the workflow's phase list in order,
   passing a PhaseContext that carries the TaskRequest and all artifacts
   emitted so far.
3. Each phase returns a PhaseResult.  On failure the runner retries up to
   max_retries (per phase), then records the failure and — unless
   abort_on_failure=True — continues to the next phase.
4. WorkflowRunner.run() returns a list[PhaseResult] in execution order.
5. AbstractWorkflow.run() is the top-level entry point; implementors
   build the phase list and delegate to WorkflowRunner.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from backbonesdk.core.artifacts.base import BaseArtifact
from backbonesdk.core.artifacts.task import TaskRequest


# ---------------------------------------------------------------------------
# Phase context — passed into every phase
# ---------------------------------------------------------------------------

@dataclass
class PhaseContext:
    """Carries shared state through a workflow run.

    Attributes
    ----------
    task:
        The original task request.  Phases must not mutate this.
    artifacts:
        Ordered list of artifacts emitted by completed phases.
        Each phase appends its output here after a successful run.
    local:
        Arbitrary per-phase scratchpad.  Cleared between phases by the runner
        so phases cannot accidentally share mutable state.
    """

    task: TaskRequest
    artifacts: list[BaseArtifact] = field(default_factory=list)
    local: dict[str, Any] = field(default_factory=dict)

    def latest_artifact(self, phase_label: str | None = None) -> BaseArtifact | None:
        """Return the most recent artifact, optionally filtered by phase label."""
        candidates = self.artifacts
        if phase_label is not None:
            candidates = [a for a in self.artifacts if a.phase.value == phase_label]
        return candidates[-1] if candidates else None


# ---------------------------------------------------------------------------
# Phase result — returned by every phase
# ---------------------------------------------------------------------------

@dataclass
class PhaseResult:
    """Records the outcome of one phase execution (including all retry attempts).

    Attributes
    ----------
    phase_name:
        Human-readable phase identifier (e.g. ``"planner"``).
    success:
        True if the phase completed without error.
    artifact:
        The artifact produced.  ``None`` on failure.
    elapsed_seconds:
        Total wall-clock seconds across all attempts (including retries).
    retries:
        Number of retry attempts made (0 = succeeded or failed on first try).
    error:
        Exception message from the last failed attempt; ``None`` on success.
    """

    phase_name: str
    success: bool
    artifact: BaseArtifact | None
    elapsed_seconds: float
    retries: int = 0
    error: str | None = None


# ---------------------------------------------------------------------------
# AbstractPhase — Protocol every phase must satisfy
# ---------------------------------------------------------------------------

@runtime_checkable
class AbstractPhase(Protocol):
    """Structural protocol for a workflow phase.

    Implementors must provide:
    - ``name: str`` — unique label for logging / PhaseResult.
    - ``max_retries: int`` — how many times the runner may retry on failure.
    - ``run(ctx) -> BaseArtifact`` — execute the phase and return a typed artifact.
      Raise any exception to signal failure; the runner handles retry + recording.
    """

    name: str
    max_retries: int

    def run(self, ctx: PhaseContext) -> BaseArtifact:
        ...


# ---------------------------------------------------------------------------
# WorkflowRunner — executes phases in sequence
# ---------------------------------------------------------------------------

class WorkflowRunner:
    """Runs a fixed sequence of phases, collecting results.

    Parameters
    ----------
    phases:
        Ordered list of phases to execute.
    abort_on_failure:
        If True, stop executing remaining phases as soon as one fails after
        exhausting retries.  Defaults to False (record and continue).
    """

    def __init__(
        self,
        phases: list[AbstractPhase],
        *,
        abort_on_failure: bool = False,
    ) -> None:
        self._phases = phases
        self._abort_on_failure = abort_on_failure

    def run(self, task: TaskRequest) -> list[PhaseResult]:
        """Execute all phases in order and return their results."""
        ctx = PhaseContext(task=task)
        results: list[PhaseResult] = []

        for phase in self._phases:
            result = self._run_phase(phase, ctx)
            results.append(result)

            if result.artifact is not None:
                ctx.artifacts.append(result.artifact)

            # Clear phase-local scratchpad between phases
            ctx.local = {}

            if not result.success and self._abort_on_failure:
                break

        return results

    @staticmethod
    def _run_phase(phase: AbstractPhase, ctx: PhaseContext) -> PhaseResult:
        """Run a single phase with retry logic.

        elapsed_seconds covers the total wall-clock time across all attempts.
        """
        last_error: str | None = None
        retries = 0
        t_start = time.monotonic()

        for attempt in range(phase.max_retries + 1):
            if attempt > 0:
                retries += 1
            try:
                artifact = phase.run(ctx)
                elapsed = time.monotonic() - t_start
                return PhaseResult(
                    phase_name=phase.name,
                    success=True,
                    artifact=artifact,
                    elapsed_seconds=elapsed,
                    retries=retries,
                    error=None,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)

        elapsed = time.monotonic() - t_start
        return PhaseResult(
            phase_name=phase.name,
            success=False,
            artifact=None,
            elapsed_seconds=elapsed,
            retries=retries,
            error=last_error,
        )


# ---------------------------------------------------------------------------
# AbstractWorkflow — contract for concrete workflow implementations
# ---------------------------------------------------------------------------

class AbstractWorkflow(ABC):
    """Base class for all BackboneSDK workflows.

    Concrete workflows (e.g. CodePatchWorkflow) must:
    - implement ``build_phases(task) -> list[AbstractPhase]`` to return the
      ordered phase list for a given task.
    - optionally override ``run()`` to add pre/post-processing.

    The default ``run()`` implementation delegates entirely to WorkflowRunner.
    """

    abort_on_failure: bool = True

    @abstractmethod
    def build_phases(self, task: TaskRequest) -> list[AbstractPhase]:
        """Return the ordered list of phases for this workflow."""
        ...

    def run(self, task: TaskRequest) -> list[PhaseResult]:
        """Execute the workflow and return per-phase results."""
        phases = self.build_phases(task)
        runner = WorkflowRunner(phases, abort_on_failure=self.abort_on_failure)
        return runner.run(task)
