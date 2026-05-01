"""Benchmark runner for Phase 11.

BenchmarkRunner:
  - Loads a BenchmarkManifest.
  - For each task, checks the fixture directory exists and runs the
    verifier_commands to determine pass/fail.
  - Writes per-task BenchmarkResult JSON files.
  - Returns a list of BenchmarkResult objects for summary generation.

Execution scope (Milestone 1A)
-------------------------------
The runner exercises the *verifier contract* of the code_patch workflow:
it runs the task's ``verifier_commands`` inside the fixture directory and
records pass/fail.  Full planner/writer/reviewer execution requires a live
Ollama instance, so the runner defaults to ``dry_run=True`` which skips
model phases and only validates the fixture layout + verifier commands.
Set ``dry_run=False`` to run the full workflow (requires Ollama).

Shell execution
---------------
All verifier commands are executed through ``ShellTool`` (the same narrow
execution model used by the workflow engine), not via raw subprocess.  This
ensures the benchmark harness is subject to the same policy enforcement,
metacharacter rejection, and command logging as production workflow runs.
Commands that are denied by policy or contain shell metacharacters return
``TaskOutcome.error`` and are recorded in ``notes``.
"""

from __future__ import annotations

import re
import sys
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backbonesdk.core.memory.signpost_memory import SignpostMemoryStore

from backbonesdk.core.benchmark.schema import (
    BenchmarkManifest,
    BenchmarkResult,
    BenchmarkTask,
    DiscoveryMode,
    TaskOutcome,
)
from backbonesdk.core.tools.base import ToolError
from backbonesdk.core.tools.shell_tools import ShellTool
from backbonesdk.core.validators.policy_checks import (
    DEFAULT_POLICY,
    CommandPolicy,
    PolicyAction,
    PolicyRule,
)

# ---------------------------------------------------------------------------
# Interpreter normalisation
# ---------------------------------------------------------------------------
# Verifier commands in the manifest may say "python" or "python3", which are
# not reliably available on PATH in all environments.  The runner rewrites
# those tokens to the interpreter that is currently executing the benchmark,
# guaranteeing reproducible execution wherever the project venv is active.
#
# The benchmark-specific policy is built at runtime so the resolved
# interpreter path is allowed through ShellTool without loosening the shared
# DEFAULT_POLICY used by the rest of the system.

_PYTHON_TOKENS = {"python", "python3"}
_MODULE_TO_PYTHON = {"mypy", "ruff"}

_PYTEST_FAILURE_RE = re.compile(
    r"(?m)^FAILED\s+(?P<path>[^:\n]+)::(?P<test>[^\s]+)\s+-\s+(?P<detail>.+)$"
)
_ASSERTION_RE = re.compile(r"(?m)^E\s+AssertionError:?\s*(?P<detail>.*)$")


def _normalize_command(cmd: str) -> str:
    """Normalize benchmark commands for the active repo environment.

    - Replace a leading ``python`` or ``python3`` token with ``sys.executable``.
    - Rewrite leading ``mypy`` and ``ruff`` invocations to ``python -m`` calls
      so they resolve inside the repo venv instead of depending on PATH.
    - Commands that already use a full path are left unchanged.
    """
    parts = cmd.split(None, 1)  # split on first whitespace
    if not parts:
        return cmd
    if parts[0] in _PYTHON_TOKENS:
        rest = parts[1] if len(parts) > 1 else ""
        return f"{sys.executable} {rest}".rstrip()
    if parts[0] in _MODULE_TO_PYTHON:
        rest = parts[1] if len(parts) > 1 else ""
        return f"{sys.executable} -m {parts[0]} {rest}".rstrip()
    return cmd


def _extract_failure_summary(detail: str) -> dict[str, str]:
    """Extract a compact, deterministic summary from pytest output."""
    summary: dict[str, str] = {"snippet": detail.strip()[:500]}
    failed_match = _PYTEST_FAILURE_RE.search(detail)
    if failed_match:
        summary["failing_test"] = f"{failed_match.group('path')}::{failed_match.group('test')}"
        summary["failure_excerpt"] = failed_match.group("detail").strip()[:200]
    assertion_match = _ASSERTION_RE.search(detail)
    if assertion_match and assertion_match.group("detail").strip():
        summary["assertion_excerpt"] = assertion_match.group("detail").strip()[:200]
    return summary


def _build_repair_packet(
    verifier_checks: list[dict],
    selected_target_files: list[str],
    previous_edits: list[str] | None = None,
) -> dict:
    """Build a compact repair packet from failing verifier checks."""
    failures: list[dict[str, str]] = []
    for check in verifier_checks:
        if check.get("passed"):
            continue
        detail = str(check.get("detail", ""))
        failure = {
            "command": str(check.get("command", "")),
            "snippet": detail.strip()[:400],
        }
        failure.update(_extract_failure_summary(detail))
        failures.append(failure)
    packet: dict[str, object] = {
        "selected_target_files": list(selected_target_files),
        "verifier_failures": failures,
    }
    if previous_edits:
        packet["previous_edits"] = list(previous_edits)
    return packet


def _is_source_like(path: str) -> bool:
    """Return True if path looks like a source/library file rather than a test."""
    lower = path.lower()
    name = Path(path).name.lower()
    if "test" in name:
        return False
    if lower.startswith("tests/") or "/tests/" in lower:
        return False
    return True


def _parse_local_imports(
    file_path: Path, fixture_root: Path, candidate_set: set[str]
) -> list[str]:
    """Return candidate relative paths that file_path imports from the same fixture.

    Uses ``ast.parse`` to find import statements and maps module names to
    candidate files in the same directory as the entry file.  Returns only
    files already in ``candidate_set``.  Returns an empty list on any parse
    error so a broken entry file never blocks execution.
    """
    import ast

    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source)
    except Exception:  # noqa: BLE001
        return []

    # Collect raw module/name references from all import nodes.
    ref_names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            # from X import Y  →  last component of X
            ref_names.append(node.module.split(".")[-1])
        elif isinstance(node, ast.Import):
            for alias in node.names:
                ref_names.append(alias.name.split(".")[-1])

    # Match stem names against candidates in the same directory as the entry file.
    try:
        entry_dir = str(file_path.relative_to(fixture_root).parent)
    except ValueError:
        return []

    promoted: list[str] = []
    ref_set = set(ref_names)
    for candidate in sorted(candidate_set):  # sorted for determinism
        if str(Path(candidate).parent) != entry_dir:
            continue
        if Path(candidate).stem in ref_set and candidate not in promoted:
            promoted.append(candidate)
    return promoted


def _apply_entry_file_priors(
    task_bucket: str,
    task_entry_files: list[str],
    candidates: list[str],
    selected: list[str],
    fixture_root: Path | None = None,
    max_source_files: int | None = None,
) -> list[str]:
    """Apply manifest entry_files as strong selection priors for bugfix tasks.

    For ``failing_test_bugfix`` tasks:

    1. Entry files that are in the candidate set are always included — they are
       the manifest-declared edit targets and constitute the strongest prior.
    2. Modules imported by the entry files and present in the candidate set are
       promoted into the boundary (import-adjacent helper recovery).
    3. Test files are dropped from the selection unless:
       - The task's own entry_files include a test file, OR
       - No source candidate remains after applying (1) and (2).
    4. When ``max_source_files`` is provided (from provenance ``edit_file_count``),
       the source boundary is pruned to that size.  The pruning respects the
       ranking order — entry_files first, import-promoted second, model-selected
       third — so high-confidence files are never dropped before low-confidence ones.
       The source anchor (entry_files) is never pruned below its own size when it
       is already within the limit.

    For all other buckets the function only promotes entry_files to the front
    without suppressing tests or pruning by count.
    """
    if not candidates:
        return selected

    candidate_set = set(candidates)

    # --- Step 1: anchor set from manifest entry_files ---
    entry_in_candidates = [f for f in task_entry_files if f in candidate_set]

    # --- Step 2: import-adjacent promotion from entry_files ---
    import_promoted: list[str] = []
    if fixture_root is not None:
        seen_promoted: set[str] = set(entry_in_candidates)
        for entry_rel in entry_in_candidates:
            entry_abs = fixture_root / entry_rel
            if entry_abs.exists():
                for imp in _parse_local_imports(entry_abs, fixture_root, candidate_set):
                    if imp not in seen_promoted:
                        import_promoted.append(imp)
                        seen_promoted.add(imp)

    is_bugfix = task_bucket == "failing_test_bugfix"

    if not is_bugfix:
        # Non-bugfix: prepend entry_files then append rest in order, no test filter.
        result: list[str] = []
        for f in entry_in_candidates + import_promoted:
            if f not in result:
                result.append(f)
        for f in selected:
            if f not in result:
                result.append(f)
        return result

    # --- Bugfix path: test-file suppression + source-grounded ordering ---

    # Does the manifest itself include test files as entry_files?
    entry_includes_tests = any(
        not _is_source_like(f) for f in entry_in_candidates
    )

    source_anchor = [f for f in entry_in_candidates if _is_source_like(f)]
    source_promoted = [f for f in import_promoted if _is_source_like(f)]
    selected_source = [
        f for f in selected
        if _is_source_like(f)
        and f not in source_anchor
        and f not in source_promoted
    ]
    selected_tests = [f for f in selected if not _is_source_like(f)]

    # Build ranked source list: anchor → import-promoted → model-selected remainder.
    ranked_source: list[str] = []
    for f in source_anchor + source_promoted + selected_source:
        if f not in ranked_source:
            ranked_source.append(f)

    # --- Step 4: prune source boundary using edit_file_count prior ---
    if max_source_files is not None and max_source_files >= 1:
        # Never prune below the anchor size (entry_files are the manifest ground truth).
        effective_limit = max(max_source_files, len(source_anchor))
        if len(ranked_source) > effective_limit:
            ranked_source = ranked_source[:effective_limit]

    have_source = bool(ranked_source)

    result = list(ranked_source)

    # Only admit test files if entry_files declare them or no source exists.
    if entry_includes_tests or not have_source:
        entry_tests = [f for f in entry_in_candidates if not _is_source_like(f)]
        for f in entry_tests:
            if f not in result:
                result.append(f)
        if not have_source:
            for f in selected_tests:
                if f not in result:
                    result.append(f)

    return result if result else selected


def _benchmark_policy() -> CommandPolicy:
    """Return DEFAULT_POLICY extended to allow the resolved sys.executable.

    The extra rules are prepended so they take priority over any DEFAULT_POLICY
    rule that might otherwise deny the full interpreter path.
    """
    extra = [
        PolicyRule(
            pattern=f"{sys.executable} -m pytest*",
            action=PolicyAction.allow,
        ),
        PolicyRule(
            pattern=f"{sys.executable} -m mypy*",
            action=PolicyAction.allow,
        ),
        PolicyRule(
            pattern=f"{sys.executable} -m ruff*",
            action=PolicyAction.allow,
        ),
        PolicyRule(
            pattern=f"{sys.executable} -c *",
            action=PolicyAction.allow,
        ),
    ]
    return CommandPolicy(
        rules=extra + DEFAULT_POLICY.rules,
        default=DEFAULT_POLICY.default,
    )


def _try_record_signpost_outcome(
    memory_store: "SignpostMemoryStore",
    result: "BenchmarkResult",
    phase_results: list,
) -> None:
    """Write a SignpostOutcomeEntry to the memory store after a task completes.

    Called only when a memory_store is configured on BenchmarkRunner.
    All exceptions are swallowed — a memory write failure must never crash
    a benchmark run.

    Only records entries when the PlanArtifact has ``hunter_metadata`` set,
    meaning the context hunter actually ran in whole_fixture mode.  Tasks
    executed in explicit mode (no hunter) produce no entry.
    """
    try:
        import re as _re
        from datetime import datetime, timezone

        from backbonesdk.core.artifacts.plan import PlanArtifact
        from backbonesdk.core.memory.signpost_memory import SignpostOutcomeEntry

        plan_artifact = next(
            (
                pr.artifact
                for pr in phase_results
                if pr.artifact is not None
                and isinstance(pr.artifact, PlanArtifact)
                and pr.artifact.hunter_metadata is not None
            ),
            None,
        )
        if plan_artifact is None:
            return

        hm = plan_artifact.hunter_metadata
        selected = set(hm.selected_paths)
        edited = set(result.edited_files)
        intersection = selected & edited

        entry = SignpostOutcomeEntry(
            task_id=result.task_id,
            workflow_type=str(result.workflow),
            timestamp=datetime.now(timezone.utc).isoformat(),
            active_signpost_names=list(hm.active_signpost_names),
            selected_paths=list(hm.selected_paths),
            candidate_count=hm.candidate_count,
            narrowed_count=hm.narrowed_count,
            edited_paths=list(result.edited_files),
            verifier_passed=(result.outcome.value == "passed"),
            selection_hit=bool(intersection),
            selection_precision=len(intersection) / max(1, len(selected)),
            selection_recall=len(intersection) / max(1, len(edited)),
            goal_token_sample=_re.findall(r"[A-Za-z0-9]+", result.task_id)[:20],
        )
        memory_store.append(entry)
    except Exception:  # noqa: BLE001
        pass  # never crash a benchmark run over a memory write failure


class BenchmarkRunner:
    """Load and execute a benchmark manifest.

    Parameters
    ----------
    manifest_path:
        Path to ``manifest.json``.
    results_root:
        Parent directory under which per-run result directories are created.
        Defaults to ``experiments/reports``.
    dry_run:
        When ``True`` (default), skip model-phase execution and run only the
        verifier commands to validate fixture correctness.
        When ``False``, attempt full workflow execution via the code_patch runner.
    run_id:
        Caller-supplied run identifier.  Auto-generated (UUID4) if omitted.
    nl_synthesizer:
        Optional callable ``(file_content: str, goal: str) -> str`` injected
        into NL tasks as ``task.context["_nl_synthesizer"]``.  When ``None``
        (the default), NL tasks use the default Ollama synthesizer which
        requires a live Ollama instance.  Pass a deterministic callable in
        tests to avoid model calls.
    nl_file_selector:
        Optional callable ``(user_goal: str, candidates: list[str]) -> list[str]``
        injected into NL tasks using ``whole_fixture`` discovery mode as
        ``task.context["_nl_file_selector"]``.  When ``None`` (the default),
        the default Ollama-backed selector is used.  Pass a deterministic
        callable in tests to avoid model calls.
    writer_model:
        Optional Ollama model name used for both the default NL writer synthesizer
        and the default whole-fixture file selector.  Only takes effect when no
        explicit ``nl_synthesizer`` / ``nl_file_selector`` is injected (i.e. in
        production runs).  When ``None`` (the default), the model configured in
        ``ModelConfig().writer`` is used unchanged.
    """

    def __init__(
        self,
        manifest_path: Path,
        results_root: Path | None = None,
        dry_run: bool = True,
        run_id: str | None = None,
        nl_synthesizer=None,
        nl_file_selector=None,
        writer_model: str | None = None,
        memory_store: "SignpostMemoryStore | None" = None,
    ) -> None:
        self.manifest_path = Path(manifest_path)
        self.fixture_root = self.manifest_path.parent
        self.results_root = Path(results_root) if results_root else (
            self.manifest_path.parents[1] / "reports"
        )
        self.dry_run = dry_run
        self.run_id = run_id or str(uuid.uuid4())
        self._manifest: BenchmarkManifest | None = None
        self._nl_synthesizer = nl_synthesizer
        self._nl_file_selector = nl_file_selector
        self._writer_model = writer_model
        self._memory_store = memory_store

    @property
    def manifest(self) -> BenchmarkManifest:
        if self._manifest is None:
            self._manifest = BenchmarkManifest.from_file(self.manifest_path)
        return self._manifest

    def run(
        self,
        task_ids: list[str] | None = None,
        buckets: list[str] | None = None,
    ) -> list[BenchmarkResult]:
        """Execute the benchmark and return all results.

        Parameters
        ----------
        task_ids:
            If provided, run only tasks with these IDs.
        buckets:
            If provided, run only tasks in these buckets.
        """
        tasks = self._select_tasks(task_ids, buckets)
        results: list[BenchmarkResult] = []

        run_dir = self.results_root / self.run_id
        results_dir = run_dir / "results"
        results_dir.mkdir(parents=True, exist_ok=True)

        logs_dir = run_dir / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)

        for task in tasks:
            result = self._run_task(task, logs_dir=logs_dir)
            results.append(result)
            self._write_result(result, results_dir)

        return results

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _select_tasks(
        self,
        task_ids: list[str] | None,
        buckets: list[str] | None,
    ) -> list[BenchmarkTask]:
        tasks = self.manifest.tasks
        if task_ids:
            tasks = [t for t in tasks if t.task_id in task_ids]
        if buckets:
            tasks = [t for t in tasks if t.bucket.value in buckets]
        return tasks

    def _run_task(self, task: BenchmarkTask, logs_dir: Path | None = None) -> BenchmarkResult:
        fixture_dir = self.fixture_root / task.fixture_dir
        start = time.monotonic()

        # Validate fixture directory exists
        if not fixture_dir.is_dir():
            return BenchmarkResult(
                run_id=self.run_id,
                task_id=task.task_id,
                bucket=task.bucket,
                workflow=task.workflow,
                outcome=TaskOutcome.error,
                notes=f"fixture_dir not found: {fixture_dir}",
                elapsed_seconds=0.0,
            )

        if task.bounded_context is not None and task.nl_context is not None:
            # Schema validation should have prevented this; fail clearly if reached.
            raise RuntimeError(
                f"Task {task.task_id!r} has both bounded_context and nl_context set — "
                "this is a schema violation that should have been caught at load time"
            )

        if self.dry_run:
            outcome, phases_run, verifier_checks, notes = self._run_verifier_only(
                task, fixture_dir, logs_dir=logs_dir
            )
            attempt_count = 1
            repair_attempted = False
            repair_notes = ""
            selected_target_files = []
            edited_files = []
        elif task.nl_context is not None:
            (
                outcome,
                phases_run,
                verifier_checks,
                notes,
                attempt_count,
                repair_attempted,
                repair_notes,
                selected_target_files,
                edited_files,
                _nl_phase_results,
            ) = self._run_nl_full_workflow(
                task, fixture_dir, logs_dir=logs_dir
            )
        else:
            outcome, phases_run, verifier_checks, notes = self._run_full_workflow(
                task, fixture_dir, logs_dir=logs_dir
            )
            attempt_count = 1
            repair_attempted = False
            repair_notes = ""
            selected_target_files = []
            edited_files = []
            _nl_phase_results = []

        elapsed = time.monotonic() - start
        result = BenchmarkResult(
            run_id=self.run_id,
            task_id=task.task_id,
            bucket=task.bucket,
            workflow=task.workflow,
            outcome=outcome,
            phases_run=phases_run,
            attempt_count=attempt_count,
            repair_attempted=repair_attempted,
            repair_notes=repair_notes,
            selected_target_files=selected_target_files,
            edited_files=edited_files,
            elapsed_seconds=round(elapsed, 3),
            verifier_checks=verifier_checks,
            notes=notes,
        )
        if self._memory_store is not None:
            _try_record_signpost_outcome(self._memory_store, result, _nl_phase_results)
        return result

    def _run_verifier_only(
        self, task: BenchmarkTask, fixture_dir: Path, logs_dir: Path | None = None
    ) -> tuple[TaskOutcome, list[str], list[dict], str]:
        """Run verifier_commands via ShellTool (policy-enforced); skip model phases.

        Each command is routed through the same ShellTool used by the workflow
        engine, giving the benchmark the same policy, metacharacter rejection,
        and command logging as production runs.  The ShellTool's repo_root is
        set to the task's fixture_dir so execution is scoped to the fixture.

        Command logs are written to ``logs_dir`` (the run's log directory inside
        ``experiments/reports/<run_id>/logs/``), never inside the fixture directory
        itself.  This keeps fixture state clean and benchmark runs non-mutating to
        tracked files.
        """
        if not task.verifier_commands:
            return TaskOutcome.skipped, [], [], "no verifier_commands defined"

        # Determine log path: use the run-level logs directory when provided so
        # that logs land in generated output (experiments/reports/) rather than
        # inside tracked fixture directories.
        if logs_dir is not None:
            log_path = logs_dir / f"{task.task_id}_commands.jsonl"
        else:
            log_path = None

        shell = ShellTool(
            repo_root=fixture_dir,
            policy=_benchmark_policy(),
            log_path=log_path,
        )

        checks: list[dict] = []
        all_passed = True

        for cmd_str in task.verifier_commands:
            # Normalize 'python'/'python3' to sys.executable for reproducibility.
            normalized = _normalize_command(cmd_str)
            try:
                result = shell.run(normalized, cwd=fixture_dir)
                passed = result.exit_code == 0
                detail = (result.output + result.error).strip()[:500]
                # Record original manifest command for readability; normalized
                # form is what was actually executed.
                checks.append({"command": cmd_str, "passed": passed, "detail": detail})
                if not passed:
                    all_passed = False
            except ToolError as exc:
                # Policy denial or metacharacter rejection — not a test failure,
                # but a harness-level error (bad command in manifest).
                checks.append({"command": cmd_str, "passed": False, "detail": str(exc)})
                all_passed = False

        outcome = TaskOutcome.passed if all_passed else TaskOutcome.failed
        return outcome, ["verifier"], checks, ""

    def _run_nl_full_workflow(
        self, task: BenchmarkTask, fixture_dir: Path, logs_dir: Path | None = None
    ) -> tuple[TaskOutcome, list[str], list[dict], str, int, bool, str, list[str], list[str]]:
        """Run the full CodePatchWorkflow in NL mode in an isolated copy of fixture_dir.

        The planner reads allowed target files; the writer synthesises and applies
        file content using ``self._nl_synthesizer`` (or the default Ollama synthesizer).
        The fixture directory is never permanently mutated — all writes go to a temp copy.

        Isolation strategy
        ------------------
        Same as ``_run_full_workflow``: ``shutil.copytree`` to a
        ``tempfile.TemporaryDirectory`` before running the workflow.
        """
        import shutil
        import tempfile

        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.artifacts.verification import VerificationArtifact
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.code_patch import CodePatchWorkflow

        nl = task.nl_context  # guaranteed non-None by caller
        assert nl is not None

        with tempfile.TemporaryDirectory(prefix="backbone_bench_nl_") as tmpdir:
            tmp_fixture = Path(tmpdir) / "fixture"
            shutil.copytree(fixture_dir, tmp_fixture)

            base_context: dict = {
                "nl_mode": True,
                "target_files": list(nl.target_files),
                "entry_files": list(task.entry_files),
                "expected_outcome": task.expected_outcome,
                "nl_discovery_mode": nl.discovery_mode.value,
            }
            if nl.discovery_mode == DiscoveryMode.whole_fixture:
                base_context["_fixture_dir"] = tmp_fixture
            # Synthesizer: injected callable takes priority (test path).
            # When an explicit nl_synthesizer is injected, use it unchanged.
            # When writer_model is set (production override), build the default
            # synthesizer with that model so the correct Ollama model is used.
            # When neither is set, leave context unset so WriterPhase falls back
            # to _make_default_nl_synthesizer() with the configured default model.
            if self._nl_synthesizer is not None:
                base_context["_nl_synthesizer"] = self._nl_synthesizer
            elif self._writer_model is not None:
                from backbonesdk.core.workflows.code_patch import (
                    _make_default_nl_synthesizer,
                )
                base_context["_nl_synthesizer"] = _make_default_nl_synthesizer(
                    model=self._writer_model
                )

            # Build a biased selector that applies entry_file priors for every
            # whole-fixture run, regardless of whether a selector is injected.
            # When no selector is injected we defer to the default Ollama-backed
            # selector from code_patch; when one is injected (e.g. in tests) we
            # wrap it.  The prior logic runs after whichever selector fires.
            if nl.discovery_mode == DiscoveryMode.whole_fixture:
                raw_selector = self._nl_file_selector
                _default_selector_fn = None  # created lazily if needed
                _writer_model_snapshot = self._writer_model  # capture for closure

                # Extract edit_file_count from provenance for source boundary pruning.
                # Only applies when provenance is present (repo-derived tasks).
                _edit_file_count: int | None = (
                    task.provenance.edit_file_count
                    if task.provenance is not None
                    else None
                )

                def _biased_selector(goal: str, candidates: list[str]) -> list[str]:
                    nonlocal _default_selector_fn
                    if raw_selector is not None:
                        selected = list(raw_selector(goal, candidates))
                    else:
                        # Lazy-initialise the default Ollama selector so Ollama
                        # is only contacted when actually needed.  Pass writer_model
                        # override when provided so the stronger model is used for
                        # file selection too.
                        from backbonesdk.core.workflows.code_patch import (
                            _make_default_nl_file_selector,
                        )
                        if _default_selector_fn is None:
                            _default_selector_fn = _make_default_nl_file_selector(
                                model=_writer_model_snapshot
                            )
                        selected = list(_default_selector_fn(goal, candidates))

                    return _apply_entry_file_priors(
                        task_bucket=task.bucket.value,
                        task_entry_files=list(task.entry_files),
                        candidates=candidates,
                        selected=selected,
                        fixture_root=tmp_fixture,
                        max_source_files=_edit_file_count,
                    )

                base_context["_nl_file_selector"] = _biased_selector

            def _run_attempt(
                *,
                user_goal: str,
                target_files: list[str],
                discovery_mode: DiscoveryMode,
                repair_packet: dict | None = None,
            ) -> tuple[
                TaskOutcome,
                list[str],
                list[dict],
                str,
                bool,
                str,
                list[str],
                list[str],
            ]:
                context = dict(base_context)
                context["target_files"] = list(target_files)
                context["nl_discovery_mode"] = discovery_mode.value
                if repair_packet is not None:
                    context["repair_packet"] = repair_packet
                task_req = TaskRequest(
                    task_id=task.task_id,
                    workflow=WorkflowType.code_patch,
                    repo_path=tmp_fixture,
                    user_goal=user_goal,
                    constraints=nl.constraints,
                    context=context,
                )
                phase_results = CodePatchWorkflow().run(task_req)
                phases_run = [r.phase_name for r in phase_results if r.success]
                failed_phases = [r.phase_name for r in phase_results if not r.success]
                escalation_note = ""
                selected_files: list[str] = list(target_files)
                previous_edits: list[str] = []
                final_edits: list[str] = []
                for pr in phase_results:
                    if pr.artifact is not None and isinstance(pr.artifact, VerificationArtifact):
                        if pr.artifact.escalation_required:
                            escalation_note = "escalation_required=True (reviewer rejected)"
                    if pr.artifact is not None and hasattr(pr.artifact, "target_files"):
                        maybe_targets = getattr(pr.artifact, "target_files", None)
                        if isinstance(maybe_targets, list) and maybe_targets:
                            selected_files = [str(p) for p in maybe_targets]
                    if pr.artifact is not None and hasattr(pr.artifact, "edits"):
                        maybe_edits = getattr(pr.artifact, "edits", None)
                        if isinstance(maybe_edits, list):
                            final_edits = [
                                str(getattr(e, "path", ""))
                                for e in maybe_edits
                                if getattr(e, "path", "")
                            ]
                            previous_edits = list(final_edits)
                verifier_checks: list[dict] = []
                all_verified = True
                if task.verifier_commands:
                    full_log_path = (
                        logs_dir / f"{task.task_id}_nl_commands.jsonl"
                        if logs_dir is not None
                        else None
                    )
                    shell = ShellTool(
                        repo_root=tmp_fixture,
                        policy=_benchmark_policy(),
                        log_path=full_log_path,
                    )
                    for cmd_str in task.verifier_commands:
                        normalized = _normalize_command(cmd_str)
                        try:
                            result = shell.run(normalized, cwd=tmp_fixture)
                            passed = result.exit_code == 0
                            detail = (result.output + result.error).strip()[:500]
                            verifier_checks.append(
                                {"command": cmd_str, "passed": passed, "detail": detail}
                            )
                            if not passed:
                                all_verified = False
                        except Exception as exc:  # noqa: BLE001
                            verifier_checks.append(
                                {"command": cmd_str, "passed": False, "detail": str(exc)}
                            )
                            all_verified = False
                if failed_phases:
                    outcome = TaskOutcome.error
                    notes = f"workflow phase(s) failed: {', '.join(failed_phases)}"
                elif escalation_note:
                    outcome = TaskOutcome.escalated
                    notes = escalation_note
                elif all_verified:
                    outcome = TaskOutcome.passed
                    notes = ""
                else:
                    outcome = TaskOutcome.failed
                    notes = "verifier commands did not all pass after NL workflow edits"
                return (
                    outcome,
                    phases_run,
                    verifier_checks,
                    notes,
                    all_verified,
                    escalation_note,
                    selected_files,
                    previous_edits,
                    final_edits,
                    phase_results,
                )

            initial_goal = task.description
            (
                outcome,
                phases_run,
                verifier_checks,
                notes,
                all_verified,
                escalation_note,
                selected_files,
                previous_edits,
                final_edits,
                _last_phase_results,
            ) = _run_attempt(
                user_goal=initial_goal,
                target_files=list(nl.target_files),
                discovery_mode=nl.discovery_mode,
            )
            # Preserve the initial attempt's phase_results for memory recording.
            # Repair attempts run in explicit mode (no context hunter, no hunter_metadata),
            # so _last_phase_results would be overwritten with None-metadata results.
            # The pattern memory write always uses the initial whole_fixture results.
            _initial_phase_results = _last_phase_results

            if outcome == TaskOutcome.failed and not escalation_note and not phases_run:
                # Nothing to repair if the workflow failed before producing a verifier result.
                return (
                    outcome,
                    phases_run,
                    verifier_checks,
                    notes,
                    1,
                    False,
                    "",
                    selected_files,
                    final_edits,
                    _initial_phase_results,
                )

            repair_attempts = 0
            repair_notes_parts: list[str] = []
            if outcome == TaskOutcome.failed and not escalation_note:
                repair_packet = _build_repair_packet(
                    verifier_checks,
                    selected_files,
                    previous_edits=previous_edits,
                )
                repair_context = str(repair_packet)
                repair_notes_parts.append("repair packet built from verifier failures")

                while repair_attempts < 2 and outcome == TaskOutcome.failed:
                    repair_attempts += 1
                    repair_goal = (
                        f"Repair attempt {repair_attempts}.\n"
                        f"File repair boundary: {', '.join(selected_files) or '(none)'}\n"
                        f"Original task: {task.description}\n"
                        f"Expected outcome: {task.expected_outcome}\n"
                        f"Structured repair packet: {repair_context}\n"
                        "Make the minimal semantic correction needed for the failing assertion "
                        "while preserving all other behavior."
                    )
                    (
                        outcome,
                        phases_run,
                        verifier_checks,
                        notes,
                        all_verified,
                        escalation_note,
                        selected_files,
                        previous_edits,
                        final_edits,
                        _last_phase_results,
                    ) = _run_attempt(
                        user_goal=repair_goal,
                        target_files=selected_files,
                        discovery_mode=DiscoveryMode.explicit,
                        repair_packet=repair_packet,
                    )
                    if outcome == TaskOutcome.passed:
                        repair_notes_parts.append(f"repair attempt {repair_attempts} passed")
                        break
                    if outcome in {TaskOutcome.error, TaskOutcome.escalated}:
                        break

            repair_notes = "; ".join(repair_notes_parts)
            attempt_count = 1 + repair_attempts
            repair_attempted = repair_attempts > 0
            return (
                outcome,
                phases_run,
                verifier_checks,
                notes,
                attempt_count,
                repair_attempted,
                repair_notes,
                selected_files,
                final_edits,
                _initial_phase_results,
            )

    def _run_full_workflow(
        self, task: BenchmarkTask, fixture_dir: Path, logs_dir: Path | None = None
    ) -> tuple[TaskOutcome, list[str], list[dict], str]:
        """Run the bounded CodePatchWorkflow in an isolated copy of fixture_dir.

        Requires ``task.bounded_context`` to be set with caller-supplied edits
        matching the CodePatchWorkflow v0 contract.  If ``bounded_context`` is
        absent the task is skipped with an honest explanation rather than faking
        execution.

        Isolation strategy
        ------------------
        The fixture directory is copied to a temporary directory so that the
        workflow's WriterPhase can apply edits without permanently mutating the
        repo-local fixture (which must stay in "before" state for dry-run
        repeatability).  The temporary copy is cleaned up on exit.
        """
        import shutil
        import tempfile

        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.artifacts.verification import VerificationArtifact
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.code_patch import CodePatchWorkflow

        if task.bounded_context is None:
            return (
                TaskOutcome.skipped,
                [],
                [],
                (
                    "no bounded_context — full execution requires caller-supplied edits "
                    "(code_patch v0 contract); set bounded_context in the manifest task "
                    "or use --dry-run to run verifier commands only"
                ),
            )

        with tempfile.TemporaryDirectory(prefix="backbone_bench_") as tmpdir:
            tmp_fixture = Path(tmpdir) / "fixture"
            shutil.copytree(fixture_dir, tmp_fixture)

            task_req = TaskRequest(
                task_id=task.task_id,
                workflow=WorkflowType.code_patch,
                repo_path=tmp_fixture,
                user_goal=task.description,
                constraints=task.bounded_context.constraints,
                context={
                    "edits": list(task.bounded_context.edits),
                    "target_files": list(task.bounded_context.target_files),
                },
            )

            phase_results = CodePatchWorkflow().run(task_req)
            phases_run = [r.phase_name for r in phase_results if r.success]
            failed_phases = [r.phase_name for r in phase_results if not r.success]

            # Collect escalation info from the VerificationArtifact if present.
            escalation_note = ""
            for pr in phase_results:
                if pr.artifact is not None and isinstance(pr.artifact, VerificationArtifact):
                    if pr.artifact.escalation_required:
                        escalation_note = "escalation_required=True (reviewer rejected)"

            # Run verifier commands in the tmp fixture to measure real outcome.
            verifier_checks: list[dict] = []
            all_verified = True
            if task.verifier_commands:
                full_log_path = (
                    logs_dir / f"{task.task_id}_full_commands.jsonl"
                    if logs_dir is not None
                    else None
                )
                shell = ShellTool(
                    repo_root=tmp_fixture,
                    policy=_benchmark_policy(),
                    log_path=full_log_path,
                )
                for cmd_str in task.verifier_commands:
                    normalized = _normalize_command(cmd_str)
                    try:
                        result = shell.run(normalized, cwd=tmp_fixture)
                        passed = result.exit_code == 0
                        detail = (result.output + result.error).strip()[:500]
                        verifier_checks.append(
                            {"command": cmd_str, "passed": passed, "detail": detail}
                        )
                        if not passed:
                            all_verified = False
                    except Exception as exc:  # noqa: BLE001
                        verifier_checks.append(
                            {"command": cmd_str, "passed": False, "detail": str(exc)}
                        )
                        all_verified = False

            # Determine outcome.
            if failed_phases:
                outcome = TaskOutcome.error
                notes = f"workflow phase(s) failed: {', '.join(failed_phases)}"
            elif escalation_note:
                outcome = TaskOutcome.escalated
                notes = escalation_note
            elif all_verified:
                outcome = TaskOutcome.passed
                notes = ""
            else:
                outcome = TaskOutcome.failed
                notes = "verifier commands did not all pass after workflow edits"

            return outcome, phases_run, verifier_checks, notes

    @staticmethod
    def _write_result(result: BenchmarkResult, results_dir: Path) -> None:
        dest = results_dir / f"{result.task_id}.json"
        dest.write_text(result.model_dump_json(indent=2))
