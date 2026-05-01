"""SQLite-backed telemetry store for Phase 9.

Schema
------
Two tables:

    phase_events
        run_id TEXT, task_id TEXT, workflow TEXT, phase_name TEXT,
        model_name TEXT, success INTEGER, elapsed_seconds REAL,
        retries INTEGER, error TEXT,
        verifier_results TEXT,     -- JSON array of {name, passed, detail} objects
        escalation_triggers TEXT,  -- JSON array of trigger name strings
        escalation_reasons  TEXT,  -- JSON array of human-readable reason strings
        human_intervention INTEGER,
        recorded_at REAL

    run_events
        run_id TEXT PRIMARY KEY, task_id TEXT, workflow TEXT,
        route TEXT,                -- JSON object  (→ RunRecord.route)
        phase_timings TEXT,        -- JSON object  (→ RunRecord.timing)
        total_elapsed_seconds REAL,
        result TEXT,
        human_intervention INTEGER,
        recorded_at REAL

Usage
-----
    store = TelemetryStore()                   # in-memory (testing)
    store = TelemetryStore(Path("runs.db"))    # persistent
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import List, Optional

from backbonesdk.core.telemetry.events import PhaseEvent, RunEvent

_IN_MEMORY = ":memory:"

_DDL = """
CREATE TABLE IF NOT EXISTS phase_events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id              TEXT NOT NULL,
    task_id             TEXT NOT NULL,
    workflow            TEXT NOT NULL,
    phase_name          TEXT NOT NULL,
    model_name          TEXT NOT NULL DEFAULT '',
    success             INTEGER NOT NULL DEFAULT 1,
    elapsed_seconds     REAL NOT NULL DEFAULT 0.0,
    retries             INTEGER NOT NULL DEFAULT 0,
    error               TEXT NOT NULL DEFAULT '',
    verifier_results    TEXT NOT NULL DEFAULT '[]',
    escalation_triggers TEXT NOT NULL DEFAULT '[]',
    escalation_reasons  TEXT NOT NULL DEFAULT '[]',
    human_intervention  INTEGER NOT NULL DEFAULT 0,
    recorded_at         REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS run_events (
    run_id              TEXT PRIMARY KEY,
    task_id             TEXT NOT NULL,
    workflow            TEXT NOT NULL,
    route               TEXT NOT NULL DEFAULT '{}',
    phase_timings       TEXT NOT NULL DEFAULT '{}',
    total_elapsed_seconds REAL NOT NULL DEFAULT 0.0,
    result              TEXT NOT NULL DEFAULT 'success',
    human_intervention  INTEGER NOT NULL DEFAULT 0,
    recorded_at         REAL NOT NULL
);
"""


class TelemetryStore:
    """SQLite-backed store for phase and run telemetry events.

    Parameters
    ----------
    db_path:
        Filesystem path for the SQLite database.  Omit (or pass ``None``)
        for an in-memory database suitable for testing.
    """

    def __init__(self, db_path: Optional[Path] = None) -> None:
        target = str(db_path) if db_path is not None else _IN_MEMORY
        self._conn = sqlite3.connect(target, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_DDL)
        self._conn.commit()

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def record_phase(self, event: PhaseEvent) -> None:
        """Insert a PhaseEvent row."""
        self._conn.execute(
            """
            INSERT INTO phase_events
                (run_id, task_id, workflow, phase_name, model_name,
                 success, elapsed_seconds, retries, error,
                 verifier_results, escalation_triggers, escalation_reasons,
                 human_intervention, recorded_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                event.run_id,
                event.task_id,
                event.workflow,
                event.phase_name,
                event.model_name,
                int(event.success),
                event.elapsed_seconds,
                event.retries,
                event.error,
                json.dumps(event.verifier_results),
                json.dumps(event.escalation_triggers),
                json.dumps(event.escalation_reasons),
                int(event.human_intervention),
                event.recorded_at,
            ),
        )
        self._conn.commit()

    def record_run(self, event: RunEvent) -> None:
        """Insert or replace a RunEvent row (idempotent on run_id)."""
        self._conn.execute(
            """
            INSERT OR REPLACE INTO run_events
                (run_id, task_id, workflow, route, phase_timings,
                 total_elapsed_seconds, result,
                 human_intervention, recorded_at)
            VALUES (?,?,?,?,?,?,?,?,?)
            """,
            (
                event.run_id,
                event.task_id,
                event.workflow,
                json.dumps(event.route),
                json.dumps(event.phase_timings),
                event.total_elapsed_seconds,
                event.result,
                int(event.human_intervention),
                event.recorded_at,
            ),
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def phases_for_run(self, run_id: str) -> List[PhaseEvent]:
        """Return all PhaseEvents for a given run, ordered by recorded_at."""
        rows = self._conn.execute(
            "SELECT * FROM phase_events WHERE run_id = ? ORDER BY recorded_at",
            (run_id,),
        ).fetchall()
        return [self._row_to_phase_event(r) for r in rows]

    def run_event(self, run_id: str) -> Optional[RunEvent]:
        """Return the RunEvent for the given run_id, or None if not found."""
        row = self._conn.execute(
            "SELECT * FROM run_events WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        return self._row_to_run_event(row) if row else None

    def runs_for_task(self, task_id: str) -> List[RunEvent]:
        """Return all RunEvents for a given task_id, ordered by recorded_at."""
        rows = self._conn.execute(
            "SELECT * FROM run_events WHERE task_id = ? ORDER BY recorded_at",
            (task_id,),
        ).fetchall()
        return [self._row_to_run_event(r) for r in rows]

    def all_runs(self) -> List[RunEvent]:
        """Return all RunEvents ordered by recorded_at."""
        rows = self._conn.execute(
            "SELECT * FROM run_events ORDER BY recorded_at"
        ).fetchall()
        return [self._row_to_run_event(r) for r in rows]

    # ------------------------------------------------------------------
    # Deserialisation helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_phase_event(row: sqlite3.Row) -> PhaseEvent:
        return PhaseEvent(
            run_id=row["run_id"],
            task_id=row["task_id"],
            workflow=row["workflow"],
            phase_name=row["phase_name"],
            model_name=row["model_name"],
            success=bool(row["success"]),
            elapsed_seconds=row["elapsed_seconds"],
            retries=row["retries"],
            error=row["error"],
            verifier_results=json.loads(row["verifier_results"]),
            escalation_triggers=json.loads(row["escalation_triggers"]),
            escalation_reasons=json.loads(row["escalation_reasons"]),
            human_intervention=bool(row["human_intervention"]),
            recorded_at=row["recorded_at"],
        )

    @staticmethod
    def _row_to_run_event(row: sqlite3.Row) -> RunEvent:
        return RunEvent(
            run_id=row["run_id"],
            task_id=row["task_id"],
            workflow=row["workflow"],
            route=json.loads(row["route"]),
            phase_timings=json.loads(row["phase_timings"]),
            total_elapsed_seconds=row["total_elapsed_seconds"],
            result=row["result"],
            human_intervention=bool(row["human_intervention"]),
            recorded_at=row["recorded_at"],
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()
