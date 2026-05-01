"""Structured inter-job reporting for decomposed extraction work.

These schemas are intended for file-based coordination between lightweight
workers. They are easy to serialize as JSON/YAML and can also be rendered as
small markdown status files when plain-text handoff is useful.

``record_attempt_on_matrix`` is the mutation helper that the bridge repair loop
calls after each verifier run.  It creates a ``WorkerStatusReport`` for the
attempt and updates the relevant ``ExtractionAxis`` statuses so the matrix
coordinator can read ``open_axes()`` to decide whether to keep retrying.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class WorkerStatus(str, Enum):
    pending = "pending"
    in_progress = "in_progress"
    blocked = "blocked"
    completed = "completed"


class ExtractionAxis(BaseModel):
    """One lane in a matrix-style extraction plan."""

    axis_id: str
    question: str
    scope_paths: list[str] = Field(default_factory=list)
    status: WorkerStatus = WorkerStatus.pending
    evidence: list[str] = Field(default_factory=list)
    findings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class WorkerStatusReport(BaseModel):
    """Per-worker progress report for structured coordination."""

    worker_id: str
    role: str
    status: WorkerStatus
    lane: str = ""
    assigned_scope: list[str] = Field(default_factory=list)
    findings: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    evidence_paths: list[str] = Field(default_factory=list)

    def to_markdown(self) -> str:
        lines = [
            f"# Worker Report: {self.worker_id}",
            "",
            f"- role: {self.role}",
            f"- status: {self.status.value}",
        ]
        if self.lane:
            lines.append(f"- lane: {self.lane}")
        if self.assigned_scope:
            lines.append(f"- assigned_scope: {', '.join(self.assigned_scope)}")
        if self.findings:
            lines.append("- findings:")
            lines.extend(f"  - {item}" for item in self.findings)
        if self.blockers:
            lines.append("- blockers:")
            lines.extend(f"  - {item}" for item in self.blockers)
        if self.next_actions:
            lines.append("- next_actions:")
            lines.extend(f"  - {item}" for item in self.next_actions)
        if self.evidence_paths:
            lines.append("- evidence_paths:")
            lines.extend(f"  - {item}" for item in self.evidence_paths)
        return "\n".join(lines)


class ExtractionMatrix(BaseModel):
    """Top-level matrix view of a decomposed extraction task."""

    task_id: str
    objective: str
    axes: list[ExtractionAxis] = Field(default_factory=list)
    reports: list[WorkerStatusReport] = Field(default_factory=list)

    def open_axes(self) -> list[ExtractionAxis]:
        return [axis for axis in self.axes if axis.status != WorkerStatus.completed]

    def to_markdown(self) -> str:
        lines = [
            f"# Extraction Matrix: {self.task_id}",
            "",
            f"Objective: {self.objective}",
            "",
            "## Axes",
        ]
        if not self.axes:
            lines.append("- none")
        for axis in self.axes:
            scope = f" [{', '.join(axis.scope_paths)}]" if axis.scope_paths else ""
            lines.append(
                f"- {axis.axis_id}: {axis.question}{scope} "
                f"(status={axis.status.value}, confidence={axis.confidence:.2f})"
            )
            for finding in axis.findings:
                lines.append(f"  - finding: {finding}")
            for action in axis.next_actions:
                lines.append(f"  - next: {action}")

        lines.extend(["", "## Reports"])
        if not self.reports:
            lines.append("- none")
        for report in self.reports:
            lines.append(
                f"- {report.worker_id}: role={report.role}, "
                f"status={report.status.value}, lane={report.lane or '-'}"
            )
        return "\n".join(lines)


def record_attempt_on_matrix(
    matrix: ExtractionMatrix,
    worker_id: str,
    *,
    strategy: str = "",
    assigned_scope: list[str] | None = None,
    passed: bool,
    classification: str,
    failure_signature: str = "",
) -> None:
    """Append a WorkerStatusReport to *matrix* and update all axis statuses.

    Called once per verifier run inside the bridge repair loop so the matrix
    stays in sync with the actual repair state.

    Parameters
    ----------
    matrix:
        The ExtractionMatrix being tracked for this instance.
    worker_id:
        Unique identifier for this attempt, e.g. ``"attempt_2_conservative_revert"``.
    strategy:
        The hypothesis / synthesis strategy used for this attempt.
    assigned_scope:
        Source file(s) that were edited in this attempt.
    passed:
        ``True`` if the verifier returned exit code 0.
    classification:
        One of ``"passed"``, ``"real_test_failure"``, ``"env_blocked"``,
        ``"config_blocked"``, ``"verifier_blocked"``.
    failure_signature:
        Short string identifying the specific failure (e.g. the failing test
        line from the verifier output).  Empty when *passed* is ``True``.

    Axis update rules
    -----------------
    - ``passed=True``                 → all axes → ``completed``, ``confidence=1.0``
    - ``real_test_failure``           → open axes → ``in_progress``; record finding
    - ``env_blocked/config_blocked/
       verifier_blocked``             → open axes → ``blocked`` (no semantic finding)
    """
    scope = assigned_scope or []

    if passed:
        worker_status = WorkerStatus.completed
        findings: list[str] = []
        blockers: list[str] = []
        next_actions: list[str] = []
    elif classification == "real_test_failure":
        worker_status = WorkerStatus.in_progress
        findings = [failure_signature] if failure_signature else []
        blockers = []
        next_actions = ["retry with different hypothesis"]
    else:
        worker_status = WorkerStatus.blocked
        findings = []
        blockers = [f"verifier: {classification}"]
        next_actions = []

    report = WorkerStatusReport(
        worker_id=worker_id,
        role="synthesizer",
        status=worker_status,
        lane=strategy,
        assigned_scope=scope,
        findings=findings,
        blockers=blockers,
        next_actions=next_actions,
        evidence_paths=scope,
    )
    matrix.reports.append(report)

    # Update axis statuses to reflect the new verifier outcome.
    for axis in matrix.axes:
        if passed:
            axis.status = WorkerStatus.completed
            axis.confidence = 1.0
            axis.findings = []
            axis.next_actions = []
        elif classification == "real_test_failure":
            if axis.status != WorkerStatus.completed:
                axis.status = WorkerStatus.in_progress
                if failure_signature:
                    axis.findings = [failure_signature]
                axis.next_actions = ["retry with different hypothesis"]
        else:
            # env/config/verifier blocked — mark pending axes as blocked but
            # do not downgrade in_progress axes that already have real signal.
            if axis.status == WorkerStatus.pending:
                axis.status = WorkerStatus.blocked
                axis.next_actions = [f"verifier blocked ({classification}); needs real test env"]
