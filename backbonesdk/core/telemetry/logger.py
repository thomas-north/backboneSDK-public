"""TelemetryLogger — thin facade that constructs events and calls TelemetryStore.

Typical usage::

    logger = TelemetryLogger(store)
    logger.log_phase(
        run_id="run-1",
        task_id="task-1",
        workflow="code_patch",
        phase_result=result,
        model_name="gemma4:26b",
        escalation_triggers=["low_confidence"],
    )
    logger.log_run(
        run_id="run-1",
        task_id="task-1",
        workflow="code_patch",
        route={"workflow": "code_patch", "model": "gemma4:26b"},
        phase_results=results,
        result="success",
    )
"""

from __future__ import annotations

from backbonesdk.core.telemetry.events import PhaseEvent, RunEvent, run_event_to_run_record  # noqa: F401
from backbonesdk.core.telemetry.store import TelemetryStore
from backbonesdk.core.workflows.base import PhaseResult


class TelemetryLogger:
    """Constructs and records telemetry events from workflow phase results.

    Parameters
    ----------
    store:
        The TelemetryStore to write events into.
    """

    def __init__(self, store: TelemetryStore) -> None:
        self._store = store

    def log_phase(
        self,
        run_id: str,
        task_id: str,
        workflow: str,
        phase_result: PhaseResult,
        *,
        model_name: str = "",
        escalation_triggers: list[str] | None = None,
        escalation_reasons: list[str] | None = None,
        human_intervention: bool = False,
    ) -> PhaseEvent:
        """Build a PhaseEvent from a PhaseResult and record it.

        Verifier check names are extracted from the artifact's ``checks``
        field when the phase name is "verifier" (VerificationArtifact).
        Other phases record an empty verifier_checks list.
        """
        verifier_results = _extract_verifier_results(phase_result)
        event = PhaseEvent(
            run_id=run_id,
            task_id=task_id,
            workflow=workflow,
            phase_name=phase_result.phase_name,
            model_name=model_name,
            success=phase_result.success,
            elapsed_seconds=phase_result.elapsed_seconds,
            retries=phase_result.retries,
            error=phase_result.error or "",
            verifier_results=verifier_results,
            escalation_triggers=escalation_triggers or [],
            escalation_reasons=escalation_reasons or [],
            human_intervention=human_intervention,
        )
        self._store.record_phase(event)
        return event

    def log_run(
        self,
        run_id: str,
        task_id: str,
        workflow: str,
        phase_results: list[PhaseResult],
        *,
        route: dict[str, str] | None = None,
        result: str = "success",
        human_intervention: bool = False,
    ) -> RunEvent:
        """Build a RunEvent summarising all phases and record it.

        ``phase_timings`` is populated from ``phase_results`` so that the
        RunEvent carries the same timing data as ``RunRecord.timing``.
        """
        phase_timings = {r.phase_name: r.elapsed_seconds for r in phase_results}
        total_elapsed = sum(phase_timings.values())
        event = RunEvent(
            run_id=run_id,
            task_id=task_id,
            workflow=workflow,
            route=route or {},
            phase_timings=phase_timings,
            total_elapsed_seconds=total_elapsed,
            result=result,
            human_intervention=human_intervention,
        )
        self._store.record_run(event)
        return event


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _extract_verifier_results(phase_result: PhaseResult) -> list[dict]:
    """Extract full CheckResult data from a VerificationArtifact, if present.

    Each returned dict has the shape::

        {"name": str, "passed": bool, "detail": str}

    matching the ``CheckResult`` fields in ``verification.py``.
    """
    artifact = phase_result.artifact
    if artifact is None:
        return []
    checks = getattr(artifact, "checks", None)
    if not checks:
        return []
    result: list[dict] = []
    for check in checks:
        if isinstance(check, dict):
            result.append({"name": str(check.get("name", "")),
                           "passed": bool(check.get("passed", False)),
                           "detail": str(check.get("detail", ""))})
        else:
            # CheckResult (Pydantic model) or any object with name/passed/detail
            result.append({
                "name": str(getattr(check, "name", "")),
                "passed": bool(getattr(check, "passed", False)),
                "detail": str(getattr(check, "detail", "")),
            })
    return result
