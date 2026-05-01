"""Pattern memory for context hunter signposts.

Records which signpost→file-type associations led to correct file selection
after each benchmark run, then adjusts future signpost boost values based on
historical accuracy.

The "chess player" payoff: after enough runs the hunter hands small models
pre-calibrated, historically-proven candidate files instead of forcing the
model to figure out file relevance from scratch.

Write path
----------
``SignpostMemoryStore.append()`` is called by the BenchmarkRunner after each
NL task completes.  It writes one ``SignpostOutcomeEntry`` as a JSONL line,
appending to ``experiments/memory/signpost_outcomes.jsonl`` by default.

Read / adjust path
------------------
``SignpostMemoryStore.score_adjustments()`` returns per-signpost boost
multipliers derived from historical ``selection_hit`` rates.  These are
applied by ``get_signposts()`` in ``signpost_registry.py`` when a
``memory_store`` is passed.

Boost adjustment formula
------------------------
    hit_rate   = (entries where signpost active AND selection_hit=True)
                 / (entries where signpost active)
    multiplier = 0.5 + hit_rate   # range [0.5, 1.5]; neutral at 1.0

Only signposts with ≥ ``min_samples`` qualifying entries receive an adjusted
multiplier.  Signposts with insufficient history are returned at ×1.0 (no
change).
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel


class SignpostOutcomeEntry(BaseModel):
    """One record of a context hunter run outcome.

    Stores both what the hunter decided and what actually happened so the
    memory store can compute selection accuracy independently of model
    synthesis quality.
    """

    model_config = {"extra": "forbid"}

    task_id: str
    workflow_type: str
    timestamp: str                      # ISO 8601 UTC

    # Hunter inputs/outputs (from PlanArtifact.hunter_metadata)
    active_signpost_names: list[str]    # signposts active during this run
    selected_paths: list[str]           # files the hunter narrowed to
    candidate_count: int                # total candidates before narrowing
    narrowed_count: int                 # candidates after narrowing

    # Ground truth (from WorkArtifact + VerificationArtifact)
    edited_paths: list[str]             # files the writer actually modified
    verifier_passed: bool               # True if VerificationStatus.passed

    # Derived metrics — computed by the caller at write time
    selection_hit: bool                 # any(ep in selected for ep in edited)
    selection_precision: float          # |edited ∩ selected| / max(1, |selected|)
    selection_recall: float             # |edited ∩ selected| / max(1, |edited|)

    # Context for future cross-task pattern analysis
    goal_token_sample: list[str]        # up to 20 tokens from the task goal/id


class SignpostMemoryStore:
    """JSONL-backed persistent store for context hunter signpost outcomes.

    One JSON object per line, append-only.  Reads on ``load()`` skip
    malformed lines silently so a corrupted entry never blocks future reads.
    No locking is needed: the BenchmarkRunner is single-writer synchronous.
    """

    def __init__(self, store_path: Path) -> None:
        self._path = store_path

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def append(self, entry: SignpostOutcomeEntry) -> None:
        """Append *entry* as a single JSONL line.

        Creates the parent directory on first write.  File is opened in
        append mode so each call is independent and atomic at the line level.
        """
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(entry.model_dump_json())
            fh.write("\n")

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def load(self) -> list[SignpostOutcomeEntry]:
        """Return all valid entries from the JSONL file.

        Returns an empty list when the file does not exist.
        Malformed lines are silently skipped — a bad entry never prevents
        reading subsequent entries.
        """
        if not self._path.exists():
            return []
        entries: list[SignpostOutcomeEntry] = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(SignpostOutcomeEntry.model_validate_json(line))
            except Exception:  # noqa: BLE001
                continue
        return entries

    # ------------------------------------------------------------------
    # Score adjustment
    # ------------------------------------------------------------------

    def score_adjustments(
        self,
        workflow_type: str,
        min_samples: int = 3,
    ) -> dict[str, float]:
        """Return boost multipliers per signpost name based on historical accuracy.

        Only signposts active in at least *min_samples* entries of the
        requested *workflow_type* receive a non-trivial multiplier.

        Returns an empty dict when the store is empty or no signpost clears
        the threshold — callers treat absent keys as ×1.0 (no adjustment).

        Multiplier formula::

            hit_rate   = hits / total_active
            multiplier = 0.5 + hit_rate   # [0.5, 1.5]
        """
        entries = [e for e in self.load() if e.workflow_type == workflow_type]
        if not entries:
            return {}

        # Build per-signpost hit/miss lists.
        hits: dict[str, int] = {}
        totals: dict[str, int] = {}
        for entry in entries:
            for name in entry.active_signpost_names:
                totals[name] = totals.get(name, 0) + 1
                if entry.selection_hit:
                    hits[name] = hits.get(name, 0) + 1

        adjustments: dict[str, float] = {}
        for name, total in totals.items():
            if total < min_samples:
                continue
            hit_rate = hits.get(name, 0) / total
            adjustments[name] = 0.5 + hit_rate
        return adjustments

    # ------------------------------------------------------------------
    # Observability
    # ------------------------------------------------------------------

    def summary(self) -> dict:
        """Return an observability summary of the store contents.

        Useful for CLI inspection without needing external tooling::

            from backbonesdk.core.memory.signpost_memory import SignpostMemoryStore
            from pathlib import Path
            store = SignpostMemoryStore(Path("experiments/memory/signpost_outcomes.jsonl"))
            import json; print(json.dumps(store.summary(), indent=2))
        """
        entries = self.load()
        if not entries:
            return {"entry_count": 0, "per_signpost": {}}

        hits: dict[str, int] = {}
        totals: dict[str, int] = {}
        for entry in entries:
            for name in entry.active_signpost_names:
                totals[name] = totals.get(name, 0) + 1
                if entry.selection_hit:
                    hits[name] = hits.get(name, 0) + 1

        per_signpost = {
            name: {
                "samples": totals[name],
                "hit_rate": round(hits.get(name, 0) / totals[name], 3),
            }
            for name in sorted(totals)
        }
        return {"entry_count": len(entries), "per_signpost": per_signpost}
