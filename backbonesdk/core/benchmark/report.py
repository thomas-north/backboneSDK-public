"""Report generation for Phase 11.

generate_report(results, run_id, run_dir):
  - Computes BenchmarkSummary from a list of BenchmarkResult objects.
  - Writes summary.json and summary.md to run_dir.
  - Returns the BenchmarkSummary.

compare_runs(run_dir_a, run_dir_b):
  - Loads two summary.json files and returns a comparison dict.
  - Writes comparison.json to the current working directory (or a supplied path).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from backbonesdk.core.benchmark.schema import (
    BenchmarkResult,
    BenchmarkSummary,
    TaskOutcome,
)


def generate_report(
    results: list[BenchmarkResult],
    run_id: str,
    run_dir: Path,
    manifest_description: str = "",
) -> BenchmarkSummary:
    """Compute summary stats, write JSON + Markdown report, return summary.

    Parameters
    ----------
    results:
        All BenchmarkResult objects from a runner.run() call.
    run_id:
        The benchmark run identifier.
    run_dir:
        Directory to write ``summary.json`` and ``summary.md`` into.
    manifest_description:
        Optional description from the manifest, included in the report.
    """
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {o.value: 0 for o in TaskOutcome}
    by_bucket: dict[str, dict[str, int]] = {}
    total_elapsed = 0.0

    for r in results:
        counts[r.outcome.value] += 1
        total_elapsed += r.elapsed_seconds
        bucket = r.bucket.value
        if bucket not in by_bucket:
            by_bucket[bucket] = {o.value: 0 for o in TaskOutcome}
        by_bucket[bucket][r.outcome.value] += 1

    total = len(results)
    passed = counts[TaskOutcome.passed.value]
    pass_rate = round(passed / total, 4) if total else 0.0

    summary = BenchmarkSummary(
        run_id=run_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        total_tasks=total,
        passed=passed,
        failed=counts[TaskOutcome.failed.value],
        escalated=counts[TaskOutcome.escalated.value],
        skipped=counts[TaskOutcome.skipped.value],
        error=counts[TaskOutcome.error.value],
        total_elapsed_seconds=round(total_elapsed, 3),
        pass_rate=pass_rate,
        by_bucket=by_bucket,
        manifest_description=manifest_description,
    )

    _write_json_summary(summary, run_dir / "summary.json")
    _write_markdown_summary(summary, results, run_dir / "summary.md")

    return summary


def compare_runs(
    run_dir_a: Path,
    run_dir_b: Path,
    output_path: Path | None = None,
) -> dict:
    """Compare two benchmark runs by their summary.json files.

    Returns a dict with per-metric deltas (b minus a).  Writes
    comparison.json if output_path is supplied.
    """
    summary_a = _load_summary(run_dir_a)
    summary_b = _load_summary(run_dir_b)

    comparison = {
        "run_id_a": summary_a["run_id"],
        "run_id_b": summary_b["run_id"],
        "delta": {
            "total_tasks": summary_b["total_tasks"] - summary_a["total_tasks"],
            "passed": summary_b["passed"] - summary_a["passed"],
            "failed": summary_b["failed"] - summary_a["failed"],
            "escalated": summary_b["escalated"] - summary_a["escalated"],
            "skipped": summary_b["skipped"] - summary_a["skipped"],
            "error": summary_b["error"] - summary_a["error"],
            "pass_rate": round(summary_b["pass_rate"] - summary_a["pass_rate"], 4),
            "total_elapsed_seconds": round(
                summary_b["total_elapsed_seconds"] - summary_a["total_elapsed_seconds"], 3
            ),
        },
    }

    if output_path:
        Path(output_path).write_text(json.dumps(comparison, indent=2))

    return comparison


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _load_summary(run_dir: Path) -> dict:
    return json.loads((Path(run_dir) / "summary.json").read_text())


def _write_json_summary(summary: BenchmarkSummary, path: Path) -> None:
    path.write_text(summary.model_dump_json(indent=2))


def _write_markdown_summary(
    summary: BenchmarkSummary,
    results: list[BenchmarkResult],
    path: Path,
) -> None:
    lines: list[str] = [
        f"# Benchmark Summary — {summary.run_id}",
        "",
        f"**Timestamp:** {summary.timestamp}  ",
        f"**Description:** {summary.manifest_description or '(none)'}  ",
        "",
        "## Totals",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Total tasks | {summary.total_tasks} |",
        f"| Passed | {summary.passed} |",
        f"| Failed | {summary.failed} |",
        f"| Escalated | {summary.escalated} |",
        f"| Skipped | {summary.skipped} |",
        f"| Error | {summary.error} |",
        f"| Pass rate | {summary.pass_rate:.1%} |",
        f"| Total elapsed | {summary.total_elapsed_seconds:.2f}s |",
        "",
        "## By Bucket",
        "",
        "| Bucket | Passed | Failed | Escalated | Skipped | Error |",
        "|--------|--------|--------|-----------|---------|-------|",
    ]

    for bucket, cnts in summary.by_bucket.items():
        lines.append(
            f"| {bucket} "
            f"| {cnts.get('passed', 0)} "
            f"| {cnts.get('failed', 0)} "
            f"| {cnts.get('escalated', 0)} "
            f"| {cnts.get('skipped', 0)} "
            f"| {cnts.get('error', 0)} |"
        )

    lines += [
        "",
        "## Task Results",
        "",
        "| Task ID | Bucket | Outcome | Elapsed (s) | Notes |",
        "|---------|--------|---------|-------------|-------|",
    ]

    for r in results:
        notes = r.notes[:60] + "…" if len(r.notes) > 60 else r.notes
        lines.append(
            f"| {r.task_id} | {r.bucket.value} | {r.outcome.value} "
            f"| {r.elapsed_seconds:.3f} | {notes} |"
        )

    lines.append("")
    path.write_text("\n".join(lines))
