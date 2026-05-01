"""Session store — per-task memory that persists across phase boundaries.

The store holds:
- The current CompactedState (updated at each compaction).
- The full ordered list of PhaseResult objects (for audit / replay if needed).
- An ArtifactIndex for direct artifact retrieval.

Next phases retrieve prior artifacts via the ArtifactIndex rather than
scanning the raw PhaseResult list.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backbonesdk.core.memory.artifact_index import ArtifactIndex
from backbonesdk.core.memory.compactor import (
    CompactedState,
    CompactionConfig,
    CompactionContext,
    CompactionTrigger,
    compact,
    should_compact,
)
from backbonesdk.core.workflows.base import PhaseResult


@dataclass
class TaskSession:
    """State kept for a single task across its workflow run.

    Attributes
    ----------
    task_id:
        The task this session belongs to.
    results:
        Full ordered list of PhaseResult objects produced so far.
    index:
        ArtifactIndex built from successful phase artifacts.
    compacted:
        Most recent CompactedState, or None if no compaction has occurred.
    compact_watermark:
        Index into ``results`` marking the first result not yet included in
        any compaction.  Updated after each successful compaction so that
        subsequent compaction-context calculations only consider new results.
    """

    task_id: str
    results: list[PhaseResult] = field(default_factory=list)
    index: ArtifactIndex = field(default_factory=ArtifactIndex)
    compacted: CompactedState | None = None
    compact_watermark: int = 0


class SessionStore:
    """In-memory store for per-task session state.

    Each task gets one TaskSession.  Sessions are created lazily on first
    access.

    Typical usage::

        store = SessionStore()
        store.record(task_id, phase_result)        # after each phase
        ctx = store.compaction_context(task_id)
        triggers = should_compact(ctx, config)
        if triggers:
            store.compact(task_id, triggers, token_estimate=...)
        artifact = store.index(task_id).latest("plan")
    """

    def __init__(self, compaction_config: CompactionConfig | None = None) -> None:
        self._sessions: dict[str, TaskSession] = {}
        self._config = compaction_config or CompactionConfig()

    # ------------------------------------------------------------------
    # Session access
    # ------------------------------------------------------------------

    def session(self, task_id: str) -> TaskSession:
        """Return the TaskSession for task_id, creating it if needed."""
        if task_id not in self._sessions:
            self._sessions[task_id] = TaskSession(task_id=task_id)
        return self._sessions[task_id]

    def index(self, task_id: str) -> ArtifactIndex:
        """Convenience accessor for the artifact index of a task."""
        return self.session(task_id).index

    def compacted_state(self, task_id: str) -> CompactedState | None:
        """Return the most recent CompactedState for a task, or None."""
        return self.session(task_id).compacted

    # ------------------------------------------------------------------
    # Recording
    # ------------------------------------------------------------------

    def record(self, task_id: str, result: PhaseResult) -> None:
        """Record a completed PhaseResult and index its artifact."""
        session = self.session(task_id)
        session.results.append(result)
        if result.artifact is not None:
            session.index.add(result.artifact)

    # ------------------------------------------------------------------
    # Compaction
    # ------------------------------------------------------------------

    def compaction_context(self, task_id: str) -> CompactionContext:
        """Build a CompactionContext from the current session state.

        token_count is approximated as the total character count of all
        phase result error strings and artifact summaries divided by 4
        (rough chars-per-token estimate).

        tool_output_chars counts characters in phase error strings as a
        proxy for accumulated tool output (Phase 9 will supply real counts).
        """
        session = self.session(task_id)
        last_compact_idx = self._last_compact_result_index(session)
        results_since = session.results[last_compact_idx:]

        tool_chars = sum(len(r.error or "") for r in results_since)
        phase_count = len(results_since)
        # Rough token estimate: sum lengths of error text and phase names / 4
        token_chars = sum(
            len(r.phase_name) + len(r.error or "")
            for r in results_since
        )
        token_count = token_chars // 4

        return CompactionContext(
            token_count=token_count,
            phase_count=phase_count,
            tool_output_chars=tool_chars,
        )

    def compact(
        self,
        task_id: str,
        triggers: set[CompactionTrigger],
        *,
        token_estimate: int = 0,
    ) -> CompactedState:
        """Compact the current session history into a CompactedState.

        Replaces the session's ``compacted`` field.  The full result list
        is retained for audit purposes.
        """
        session = self.session(task_id)
        state = compact(
            task_id,
            session.results,
            triggers=triggers,
            token_estimate=token_estimate,
        )
        session.compacted = state
        session.compact_watermark = len(session.results)
        return state

    def compact_if_needed(
        self,
        task_id: str,
        *,
        token_estimate: int = 0,
    ) -> CompactedState | None:
        """Check triggers and compact if any are active.

        Returns the new CompactedState if compaction occurred, else None.
        """
        ctx = self.compaction_context(task_id)
        triggers = should_compact(ctx, self._config)
        if triggers:
            return self.compact(task_id, triggers, token_estimate=token_estimate)
        return None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _last_compact_result_index(session: TaskSession) -> int:
        """Return the index of the first result not yet included in a compaction.

        Returns ``session.compact_watermark``, which is updated to
        ``len(session.results)`` after each successful compaction.  This
        ensures that compaction context only counts results recorded *since*
        the last compaction, not the full history.
        """
        return session.compact_watermark
