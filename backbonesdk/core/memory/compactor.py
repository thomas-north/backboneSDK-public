"""Compactor — structured phase-history compaction.

Compaction converts a list of PhaseResult objects into a CompactedState that
captures the essential facts needed for subsequent phases, without requiring
access to the full history.

Trigger rules
-------------
Three deterministic triggers are supported, each representable as a pure
function check:

1. ``phase_boundary`` — compact at the end of every phase (always eligible).
2. ``budget_exceeded`` — compact when the estimated token count exceeds the
   configured threshold (default: 32 000).
3. ``tool_output_heavy`` — compact after accumulated tool output exceeds the
   configured character threshold (default: 20 000 chars).

Triggers are checked by ``should_compact(ctx, config)`` which returns the
set of active triggers.  The caller decides whether to act on them.

Compaction output shape
-----------------------
``CompactedState`` is a structured dataclass — not prose.  Callers can
inspect individual fields rather than parsing a blob of text.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from backbonesdk.core.workflows.base import PhaseResult


# ---------------------------------------------------------------------------
# Compaction trigger rules
# ---------------------------------------------------------------------------

class CompactionTrigger(str, Enum):
    """Named reason why compaction was requested."""
    phase_boundary = "phase_boundary"
    budget_exceeded = "budget_exceeded"
    tool_output_heavy = "tool_output_heavy"


@dataclass(frozen=True)
class CompactionConfig:
    """Thresholds that govern when compaction is triggered.

    Attributes
    ----------
    token_budget:
        Compact when ``CompactionContext.token_count`` exceeds this value.
    tool_output_char_threshold:
        Compact when accumulated tool output characters exceed this value.
    """

    token_budget: int = 32_000
    tool_output_char_threshold: int = 20_000


@dataclass(frozen=True)
class CompactionContext:
    """Observable state used to evaluate compaction triggers.

    Attributes
    ----------
    token_count:
        Estimated tokens consumed so far in the current run.
    phase_count:
        Number of phases completed since the last compaction.
    tool_output_chars:
        Total characters of raw tool output accumulated since last compaction.
    """

    token_count: int = 0
    phase_count: int = 0
    tool_output_chars: int = 0


def should_compact(
    ctx: CompactionContext,
    config: CompactionConfig | None = None,
) -> set[CompactionTrigger]:
    """Return the set of active compaction triggers for the given context.

    An empty set means no trigger is active.  A non-empty set means at least
    one trigger fired and compaction is warranted.

    ``phase_boundary`` fires whenever ``ctx.phase_count >= 1``, i.e. at
    least one phase has completed since the last compaction.
    """
    cfg = config or CompactionConfig()
    triggers: set[CompactionTrigger] = set()

    if ctx.phase_count >= 1:
        triggers.add(CompactionTrigger.phase_boundary)

    if ctx.token_count > cfg.token_budget:
        triggers.add(CompactionTrigger.budget_exceeded)

    if ctx.tool_output_chars > cfg.tool_output_char_threshold:
        triggers.add(CompactionTrigger.tool_output_heavy)

    return triggers


# ---------------------------------------------------------------------------
# Compacted state
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ArtifactRef:
    """Lightweight reference to an artifact, used inside CompactedState.

    Does not hold the full artifact — just enough to locate or describe it.

    Attributes
    ----------
    task_id:
        The task this artifact belongs to.
    phase:
        Phase label string (e.g. ``"plan"``, ``"work"``).
    artifact_type:
        Python class name of the artifact (e.g. ``"PlanArtifact"``).
    summary:
        One-line human-readable description of what the artifact contains.
    """

    task_id: str
    phase: str
    artifact_type: str
    summary: str


@dataclass(frozen=True)
class CompactedState:
    """Structured summary of completed phase history.

    Attributes
    ----------
    task_id:
        The task this state belongs to.
    decisions:
        Ordered list of decisions taken during the compacted phases
        (e.g. ``"planner selected target_files=['fix.py']"``).
    unresolved_issues:
        Issues that remain open after the compacted phases.
    artifact_refs:
        Lightweight references to artifacts produced, sufficient to
        locate them in an ArtifactIndex without replaying history.
    triggers:
        The set of CompactionTrigger values that caused this compaction.
    token_estimate:
        Estimated tokens in the history that was compacted away.
    """

    task_id: str
    decisions: list[str]
    unresolved_issues: list[str]
    artifact_refs: list[ArtifactRef]
    triggers: set[CompactionTrigger]
    token_estimate: int = 0


# ---------------------------------------------------------------------------
# compact() — pure function
# ---------------------------------------------------------------------------

def compact(
    task_id: str,
    results: list[PhaseResult],
    *,
    triggers: set[CompactionTrigger] | None = None,
    token_estimate: int = 0,
) -> CompactedState:
    """Compact a list of PhaseResult objects into a structured CompactedState.

    Parameters
    ----------
    task_id:
        The task these results belong to.
    results:
        Ordered list of PhaseResult objects from the workflow run so far.
    triggers:
        The triggers that caused this compaction.  Defaults to
        ``{CompactionTrigger.phase_boundary}``.
    token_estimate:
        Estimated tokens in the history being compacted.

    Returns
    -------
    CompactedState
        Structured facts extracted from the results.  No prose blobs.
    """
    if triggers is None:
        triggers = {CompactionTrigger.phase_boundary}

    decisions: list[str] = []
    unresolved_issues: list[str] = []
    artifact_refs: list[ArtifactRef] = []

    for result in results:
        # Record the phase outcome as a decision fact
        if result.success:
            decisions.append(
                f"{result.phase_name}: succeeded"
                + (f" (retries={result.retries})" if result.retries else "")
            )
        else:
            decisions.append(
                f"{result.phase_name}: failed — {result.error or 'unknown error'}"
            )
            unresolved_issues.append(
                f"Phase '{result.phase_name}' failed: {result.error or 'unknown error'}"
            )

        if result.artifact is not None:
            artifact = result.artifact
            # Build a short summary from well-known artifact fields
            summary = _artifact_summary(artifact)
            artifact_refs.append(ArtifactRef(
                task_id=artifact.task_id,
                phase=artifact.phase.value,
                artifact_type=type(artifact).__name__,
                summary=summary,
            ))

            # Extract open issues from WorkArtifact
            open_issues = getattr(artifact, "open_issues", [])
            for issue in open_issues:
                unresolved_issues.append(f"[{result.phase_name}] {issue}")

            # Extract reviewer issues
            issues_found = getattr(artifact, "issues_found", [])
            required = getattr(artifact, "required_followups", [])
            for issue in issues_found:
                unresolved_issues.append(f"[{result.phase_name}] {issue}")
            for followup in required:
                unresolved_issues.append(f"[{result.phase_name}] required: {followup}")

    return CompactedState(
        task_id=task_id,
        decisions=decisions,
        unresolved_issues=unresolved_issues,
        artifact_refs=artifact_refs,
        triggers=triggers,
        token_estimate=token_estimate,
    )


def _artifact_summary(artifact: object) -> str:
    """Build a one-line summary from known artifact fields."""
    parts: list[str] = []

    summary = getattr(artifact, "summary", None)
    if summary:
        parts.append(f"summary={summary!r}")

    target_files = getattr(artifact, "target_files", None)
    if target_files:
        parts.append(f"target_files={target_files!r}")

    confidence = getattr(artifact, "confidence", None)
    if confidence is not None:
        parts.append(f"confidence={confidence}")

    approval = getattr(artifact, "approval", None)
    if approval is not None:
        parts.append(f"approval={approval!r}")

    final_status = getattr(artifact, "final_status", None)
    if final_status is not None:
        parts.append(f"final_status={final_status!r}")

    edits = getattr(artifact, "edits", None)
    if edits is not None:
        parts.append(f"edits={len(edits)}")

    return "; ".join(parts) if parts else type(artifact).__name__
