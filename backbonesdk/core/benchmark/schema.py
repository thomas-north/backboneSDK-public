"""Benchmark task schema for Phase 11.

Two-level structure:
  BenchmarkManifest — top-level manifest file (manifest.json)
  BenchmarkTask     — one entry per task

Result types:
  BenchmarkResult   — outcome of running one task
  BenchmarkSummary  — aggregate over a full benchmark run

Bounded execution context (Benchmark Cycle 1):
  BoundedContext    — caller-supplied edits required by CodePatchWorkflow v0

NL execution context (Cycles 1–3+):
  NLContext         — natural-language task with optional whole-fixture discovery
  DiscoveryMode     — explicit (pre-specified target_files) or whole_fixture
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field, model_validator


class BoundedContext(BaseModel):
    """Caller-supplied context matching the CodePatchWorkflow v0 contract.

    CodePatchWorkflow v0 requires pre-computed edits from the caller — it cannot
    synthesise edits from a natural-language goal alone.  A ``BoundedContext``
    carries exactly the data that must appear in ``task.context`` for a full
    workflow run to produce meaningful output.

    Fields
    ------
    edits:
        List of ``{"path": str, "content": str}`` dicts.  Each entry is a file
        path (relative to ``fixture_dir``) and its complete new content after
        the intended edit is applied.
    target_files:
        Explicit file hints for the planner phase.  When provided these take
        priority over paths derived from ``edits``.
    constraints:
        Optional task-level constraints forwarded to the reviewer phase.
    """

    model_config = {"extra": "forbid"}

    edits: list[dict[str, str]] = Field(default_factory=list)
    target_files: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class TaskProvenance(BaseModel):
    """Source metadata for benchmark tasks derived from real upstream history."""

    model_config = {"extra": "forbid"}

    source_repo: str
    source_commit: str
    source_summary: str
    edit_file_count: int = Field(ge=1)


class DiscoveryMode(str, Enum):
    """Controls how the planner locates target files in NL mode.

    explicit:
        Pre-specified ``target_files`` are authoritative.  The planner reads
        only those files.  This is the default and matches the behaviour of
        all Cycle 1–3 manifests.

    whole_fixture:
        ``target_files`` may be empty.  The planner enumerates all ``.py``
        files within the fixture directory (excluding ``__pycache__``, hidden
        paths, ``logs/``, and ``.pyc`` files) and uses a model-backed
        selector (or an injected ``_nl_file_selector`` callable) to choose
        which files are relevant to the task goal.
    """

    explicit = "explicit"
    whole_fixture = "whole_fixture"


class NLContext(BaseModel):
    """Natural-language task context for NL-mode benchmark execution.

    Unlike ``BoundedContext``, ``NLContext`` carries no pre-computed edits.
    The planner reads the listed ``target_files`` (``explicit`` mode) or
    enumerates the fixture and selects relevant files (``whole_fixture`` mode).

    Fields
    ------
    discovery_mode:
        ``explicit`` (default) or ``whole_fixture``.  Existing Cycle 1–3
        manifests omit this field and get ``explicit`` automatically.
    target_files:
        Files the planner is permitted to read (relative to ``fixture_dir``).
        Required in ``explicit`` mode; may be empty in ``whole_fixture`` mode.
    constraints:
        Optional task-level constraints forwarded to the runner.
    """

    model_config = {"extra": "forbid"}

    discovery_mode: DiscoveryMode = DiscoveryMode.explicit
    target_files: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class TaskBucket(str, Enum):
    """Coarse category for a benchmark task."""

    failing_test_bugfix = "failing_test_bugfix"
    small_feature_addition = "small_feature_addition"
    contained_refactor = "contained_refactor"
    test_generation = "test_generation"
    lint_type_remediation = "lint_type_remediation"
    repo_understanding_summary = "repo_understanding_summary"


class TaskOutcome(str, Enum):
    """Result of executing one benchmark task."""

    passed = "passed"
    failed = "failed"
    escalated = "escalated"
    skipped = "skipped"
    error = "error"


class BenchmarkTask(BaseModel):
    """Schema for a single benchmark task entry.

    Each task points to a ``fixture_dir`` inside
    ``experiments/benchmark_tasks/`` that contains a minimal self-contained
    repository fixture (source files + tests) needed to exercise the task.

    Fields
    ------
    task_id:
        Unique identifier, e.g. ``"bt-001"``.
    bucket:
        Coarse category; one of the six ``TaskBucket`` values.
    description:
        One-sentence human-readable description of what the task asks.
    fixture_dir:
        Directory name (relative to ``experiments/benchmark_tasks/``)
        containing the fixture files for this task.
    entry_files:
        Files the workflow should open first (relative to ``fixture_dir``).
    expected_outcome:
        Free-text description of the correct result (human-readable).
    verifier_commands:
        Shell commands that confirm success when run inside ``fixture_dir``.
        Commands must be allowable under the tool policy (e.g. pytest).
    workflow:
        Workflow type.  Always ``"code_patch"`` for Milestone 1A.
    tags:
        Optional labels for filtering.
    """

    model_config = {"extra": "forbid"}

    task_id: str
    bucket: TaskBucket
    description: str
    fixture_dir: str
    entry_files: list[str] = Field(default_factory=list)
    expected_outcome: str
    verifier_commands: list[str] = Field(default_factory=list)
    workflow: str = "code_patch"
    tags: list[str] = Field(default_factory=list)
    bounded_context: BoundedContext | None = None
    nl_context: NLContext | None = None
    provenance: TaskProvenance | None = None

    @model_validator(mode="after")
    def _validate_task(self) -> "BenchmarkTask":
        if not self.description.strip():
            raise ValueError("description must not be empty")
        if not self.fixture_dir.strip():
            raise ValueError("fixture_dir must not be empty")
        if self.bounded_context is not None and self.nl_context is not None:
            raise ValueError(
                "bounded_context and nl_context are mutually exclusive; "
                "a task must specify at most one execution mode"
            )
        if self.nl_context is not None:
            if self.nl_context.discovery_mode == DiscoveryMode.whole_fixture and self.nl_context.target_files:
                raise ValueError(
                    "whole_fixture discovery tasks must set target_files to []"
                )
        return self


class BenchmarkManifest(BaseModel):
    """Top-level manifest file for the benchmark suite.

    Stored as ``experiments/benchmark_tasks/manifest.json``.

    Fields
    ------
    schema_version:
        Semver string for the manifest format.  ``"1.0"`` for Phase 11.
    description:
        Human-readable description of the suite.
    tasks:
        List of all benchmark tasks.  task_id values must be unique.
    """

    model_config = {"extra": "forbid"}

    schema_version: Annotated[str, Field(pattern=r"^\d+\.\d+$")] = "1.0"
    description: str = ""
    tasks: list[BenchmarkTask] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique_task_ids(self) -> "BenchmarkManifest":
        ids = [t.task_id for t in self.tasks]
        if len(ids) != len(set(ids)):
            seen: set[str] = set()
            dupes = [i for i in ids if i in seen or seen.add(i)]  # type: ignore[func-returns-value]
            raise ValueError(f"duplicate task_id values: {dupes}")
        return self

    @classmethod
    def from_file(cls, path: "Path") -> "BenchmarkManifest":  # type: ignore[name-defined]
        """Load and validate a manifest from a JSON file."""
        import json
        from pathlib import Path as _Path

        data = json.loads(_Path(path).read_text())
        return cls.model_validate(data)


class BenchmarkResult(BaseModel):
    """Outcome of running one benchmark task.

    Written to ``experiments/reports/<run_id>/results/<task_id>.json``.
    """

    model_config = {"extra": "forbid"}

    run_id: str
    task_id: str
    bucket: TaskBucket
    workflow: str
    outcome: TaskOutcome
    phases_run: list[str] = Field(default_factory=list)
    attempt_count: int = 1
    repair_attempted: bool = False
    repair_notes: str = ""
    selected_target_files: list[str] = Field(default_factory=list)
    edited_files: list[str] = Field(default_factory=list)
    elapsed_seconds: float = 0.0
    escalation_triggers: list[str] = Field(default_factory=list)
    escalation_reasons: list[str] = Field(default_factory=list)
    verifier_checks: list[dict] = Field(default_factory=list)
    notes: str = ""
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class BenchmarkSummary(BaseModel):
    """Aggregate summary of a full benchmark run.

    Written to ``experiments/reports/<run_id>/summary.json`` and
    ``experiments/reports/<run_id>/summary.md``.
    """

    model_config = {"extra": "forbid"}

    run_id: str
    timestamp: str
    total_tasks: int
    passed: int
    failed: int
    escalated: int
    skipped: int
    error: int
    total_elapsed_seconds: float
    pass_rate: float
    by_bucket: dict[str, dict[str, int]] = Field(default_factory=dict)
    manifest_description: str = ""
