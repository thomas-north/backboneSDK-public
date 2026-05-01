"""Telemetry event schema for Phase 9.

Two event types:
- PhaseEvent: one record per phase per run.
- RunEvent: one record per completed run.

Both are plain frozen dataclasses — no ORM, no Pydantic overhead here.
The store serialises/deserialises JSON fields itself.

RunRecord alignment
-------------------
``RunEvent`` carries the same logical fields as ``RunRecord`` (route, per-phase
timings, result).  Use ``run_event_to_run_record()`` in this module to convert
a ``RunEvent`` into a ``RunRecord`` without duplicating the schema.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PhaseEvent:
    """One telemetry record per phase execution.

    Fields
    ------
    run_id:
        Unique identifier for the workflow run (caller-supplied UUID string).
    task_id:
        Task being processed.
    workflow:
        Workflow name, e.g. "code_patch".
    phase_name:
        Name of the phase that produced this event, e.g. "planner".
    model_name:
        Model chosen for this phase (empty string if not applicable).
    success:
        Whether the phase completed without error.
    elapsed_seconds:
        Wall-clock time for the phase (all attempts).
    retries:
        Number of retry attempts beyond the first.
    error:
        Error message if the phase failed, else empty string.
    verifier_results:
        List of check result dicts from VerificationArtifact (verifier phase only).
        Each dict has the shape ``{"name": str, "passed": bool, "detail": str}``.
        Empty for non-verifier phases.
    escalation_triggers:
        List of escalation trigger strings active at the end of this phase.
    escalation_reasons:
        Human-readable reason strings parallel to ``escalation_triggers``.
        Empty for phases where no escalation fired.
    human_intervention:
        True if human approval or intervention was required.
    recorded_at:
        Unix timestamp when this event was created.
    """

    run_id: str
    task_id: str
    workflow: str
    phase_name: str
    model_name: str = ""
    success: bool = True
    elapsed_seconds: float = 0.0
    retries: int = 0
    error: str = ""
    verifier_results: list[dict[str, Any]] = field(default_factory=list)
    escalation_triggers: list[str] = field(default_factory=list)
    escalation_reasons: list[str] = field(default_factory=list)
    human_intervention: bool = False
    recorded_at: float = field(default_factory=time.time)


@dataclass(frozen=True)
class RunEvent:
    """One telemetry record per completed workflow run.

    Alignment with RunRecord
    ------------------------
    ``RunEvent`` is the telemetry representation of a completed run.  It
    carries the same core fields as ``RunRecord``:

    - ``route``         → ``RunRecord.route``
    - ``phase_timings`` → ``RunRecord.timing``  (phase_name → elapsed_seconds)
    - ``result``        → ``RunRecord.result``

    Convert with::

        from backbonesdk.core.telemetry.events import run_event_to_run_record
        record = run_event_to_run_record(event)

    Fields
    ------
    run_id:
        Same identifier as the PhaseEvents for this run.
    task_id:
        Task being processed.
    workflow:
        Workflow name.
    route:
        Dict of routing decisions, e.g. {"workflow": "code_patch", "model": "gemma4:26b"}.
    phase_timings:
        Per-phase elapsed times keyed by phase name, e.g. {"planner": 0.8, "writer": 3.1}.
        Mirrors ``RunRecord.timing``.
    total_elapsed_seconds:
        Sum of all phase elapsed times (derived convenience field).
    result:
        Run outcome: "success", "failure", or "escalated".
    human_intervention:
        True if any phase in the run required human intervention.
    recorded_at:
        Unix timestamp when this event was created.
    """

    run_id: str
    task_id: str
    workflow: str
    route: dict[str, str] = field(default_factory=dict)
    phase_timings: dict[str, float] = field(default_factory=dict)
    total_elapsed_seconds: float = 0.0
    result: str = "success"
    human_intervention: bool = False
    recorded_at: float = field(default_factory=time.time)


def run_event_to_run_record(event: RunEvent) -> "Any":
    """Convert a RunEvent to a RunRecord.

    Imports RunRecord lazily to avoid a circular import between the telemetry
    and artifacts layers.  The returned object is a fully validated RunRecord.
    """
    from backbonesdk.core.artifacts.run_record import RunRecord
    from backbonesdk.core.enums import RunResult, WorkflowType

    return RunRecord(
        run_id=event.run_id,
        task_id=event.task_id,
        workflow=WorkflowType(event.workflow),
        route=dict(event.route),
        timing=dict(event.phase_timings),
        result=RunResult(event.result),
    )
