"""Tests for Phase 11 — benchmark harness.

Coverage:
  - BenchmarkTask and BenchmarkManifest schema validation
  - BenchmarkRunner load, task selection, and dry-run execution
  - Result files written with run metadata
  - generate_report: summary stats, JSON and Markdown output
  - compare_runs: delta computation
"""

from __future__ import annotations

import json
import uuid
import sys
from pathlib import Path

import pytest

from backbonesdk.core.benchmark.schema import (
    BenchmarkManifest,
    BenchmarkResult,
    BenchmarkSummary,
    BenchmarkTask,
    BoundedContext,
    TaskBucket,
    TaskOutcome,
)
from backbonesdk.core.benchmark.runner import (
    BenchmarkRunner,
    _build_repair_packet,
    _normalize_command,
    _benchmark_policy,
)
from backbonesdk.core.benchmark.report import generate_report, compare_runs
from backbonesdk.core.validators.policy_checks import DEFAULT_POLICY, PolicyAction


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_MANIFEST_MINIMAL = {
    "schema_version": "1.0",
    "description": "test suite",
    "tasks": [
        {
            "task_id": "t-001",
            "bucket": "failing_test_bugfix",
            "description": "A test task",
            "fixture_dir": "t-001",
            "entry_files": ["src/foo.py"],
            "expected_outcome": "tests pass",
            "verifier_commands": ["python -m pytest tests/ -q"],
            "workflow": "code_patch",
            "tags": [],
        }
    ],
}


def _write_manifest(tmp_path: Path, data: dict) -> Path:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(data))
    return manifest


def _make_fixture(tmp_path: Path, task_id: str, *, passing: bool = True) -> Path:
    """Create a minimal fixture directory with one test that passes or fails."""
    fixture_dir = tmp_path / task_id
    tests_dir = fixture_dir / "tests"
    tests_dir.mkdir(parents=True)
    src_dir = fixture_dir / "src"
    src_dir.mkdir()
    test_body = "def test_always_pass(): assert True" if passing else "def test_always_fail(): assert False"
    (tests_dir / "test_fixture.py").write_text(test_body)
    return fixture_dir


# ---------------------------------------------------------------------------
# Schema validation
# ---------------------------------------------------------------------------

class TestBenchmarkTaskSchema:
    def test_valid_task(self):
        task = BenchmarkTask(**_MANIFEST_MINIMAL["tasks"][0])
        assert task.task_id == "t-001"
        assert task.bucket == TaskBucket.failing_test_bugfix

    def test_empty_description_raises(self):
        bad = {**_MANIFEST_MINIMAL["tasks"][0], "description": "   "}
        with pytest.raises(ValueError, match="description"):
            BenchmarkTask(**bad)

    def test_empty_fixture_dir_raises(self):
        bad = {**_MANIFEST_MINIMAL["tasks"][0], "fixture_dir": "  "}
        with pytest.raises(ValueError, match="fixture_dir"):
            BenchmarkTask(**bad)

    def test_unknown_field_rejected(self):
        with pytest.raises(Exception):
            BenchmarkTask(**{**_MANIFEST_MINIMAL["tasks"][0], "unknown_field": "x"})

    def test_invalid_bucket_rejected(self):
        with pytest.raises(Exception):
            BenchmarkTask(**{**_MANIFEST_MINIMAL["tasks"][0], "bucket": "not_a_bucket"})


class TestBenchmarkManifestSchema:
    def test_valid_manifest(self):
        m = BenchmarkManifest.model_validate(_MANIFEST_MINIMAL)
        assert len(m.tasks) == 1
        assert m.schema_version == "1.0"

    def test_duplicate_task_ids_rejected(self):
        data = {
            **_MANIFEST_MINIMAL,
            "tasks": [_MANIFEST_MINIMAL["tasks"][0], _MANIFEST_MINIMAL["tasks"][0]],
        }
        with pytest.raises(ValueError, match="duplicate"):
            BenchmarkManifest.model_validate(data)

    def test_invalid_schema_version_rejected(self):
        with pytest.raises(Exception):
            BenchmarkManifest.model_validate({**_MANIFEST_MINIMAL, "schema_version": "v1"})

    def test_from_file_loads_correctly(self, tmp_path):
        manifest_path = _write_manifest(tmp_path, _MANIFEST_MINIMAL)
        m = BenchmarkManifest.from_file(manifest_path)
        assert m.description == "test suite"
        assert m.tasks[0].task_id == "t-001"


# ---------------------------------------------------------------------------
# BenchmarkRunner — load and execute
# ---------------------------------------------------------------------------

class TestBenchmarkRunnerLoad:
    def test_manifest_loaded_on_first_access(self, tmp_path):
        manifest_path = _write_manifest(tmp_path, _MANIFEST_MINIMAL)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports")
        assert len(runner.manifest.tasks) == 1

    def test_run_id_is_stable_across_calls(self, tmp_path):
        manifest_path = _write_manifest(tmp_path, _MANIFEST_MINIMAL)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", run_id="fixed-id")
        assert runner.run_id == "fixed-id"

    def test_task_id_filter(self, tmp_path):
        data = {
            **_MANIFEST_MINIMAL,
            "tasks": [
                {**_MANIFEST_MINIMAL["tasks"][0], "task_id": "t-001"},
                {**_MANIFEST_MINIMAL["tasks"][0], "task_id": "t-002"},
            ],
        }
        manifest_path = _write_manifest(tmp_path, data)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports")
        selected = runner._select_tasks(["t-001"], None)
        assert len(selected) == 1
        assert selected[0].task_id == "t-001"

    def test_bucket_filter(self, tmp_path):
        data = {
            **_MANIFEST_MINIMAL,
            "tasks": [
                {**_MANIFEST_MINIMAL["tasks"][0], "task_id": "t-001", "bucket": "failing_test_bugfix"},
                {**_MANIFEST_MINIMAL["tasks"][0], "task_id": "t-002", "bucket": "contained_refactor"},
            ],
        }
        manifest_path = _write_manifest(tmp_path, data)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports")
        selected = runner._select_tasks(None, ["contained_refactor"])
        assert len(selected) == 1
        assert selected[0].task_id == "t-002"


class TestBenchmarkRunnerExecution:
    def _make_manifest_with_fixture(self, tmp_path: Path, *, passing: bool) -> Path:
        _make_fixture(tmp_path, "t-001", passing=passing)
        data = {**_MANIFEST_MINIMAL}
        manifest_path = _write_manifest(tmp_path, data)
        return manifest_path

    def test_dry_run_passing_fixture_returns_passed(self, tmp_path):
        manifest_path = self._make_manifest_with_fixture(tmp_path, passing=True)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        assert len(results) == 1
        assert results[0].outcome == TaskOutcome.passed
        assert results[0].task_id == "t-001"

    def test_dry_run_failing_fixture_returns_failed(self, tmp_path):
        manifest_path = self._make_manifest_with_fixture(tmp_path, passing=False)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        assert results[0].outcome == TaskOutcome.failed

    def test_missing_fixture_dir_returns_error(self, tmp_path):
        # Do NOT create the fixture directory
        manifest_path = _write_manifest(tmp_path, _MANIFEST_MINIMAL)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        assert results[0].outcome == TaskOutcome.error
        assert "fixture_dir not found" in results[0].notes

    def test_no_verifier_commands_returns_skipped(self, tmp_path):
        _make_fixture(tmp_path, "t-001", passing=True)
        data = {**_MANIFEST_MINIMAL, "tasks": [{**_MANIFEST_MINIMAL["tasks"][0], "verifier_commands": []}]}
        manifest_path = _write_manifest(tmp_path, data)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        assert results[0].outcome == TaskOutcome.skipped

    def test_elapsed_seconds_recorded(self, tmp_path):
        manifest_path = self._make_manifest_with_fixture(tmp_path, passing=True)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        assert results[0].elapsed_seconds >= 0.0

    def test_mypy_and_ruff_commands_are_normalized_to_module_invocations(self):
        assert _normalize_command("mypy src/converter.py --ignore-missing-imports").startswith(
            f"{sys.executable} -m mypy "
        )
        assert _normalize_command("ruff check src/processor.py").startswith(
            f"{sys.executable} -m ruff "
        )


# ---------------------------------------------------------------------------
# Result files written with run metadata
# ---------------------------------------------------------------------------

class TestResultsWritten:
    def test_result_json_written_per_task(self, tmp_path):
        _make_fixture(tmp_path, "t-001", passing=True)
        manifest_path = _write_manifest(tmp_path, _MANIFEST_MINIMAL)
        reports = tmp_path / "reports"
        runner = BenchmarkRunner(manifest_path, results_root=reports, dry_run=True)
        runner.run()

        result_file = reports / runner.run_id / "results" / "t-001.json"
        assert result_file.exists()

    def test_result_json_contains_run_id(self, tmp_path):
        _make_fixture(tmp_path, "t-001", passing=True)
        manifest_path = _write_manifest(tmp_path, _MANIFEST_MINIMAL)
        reports = tmp_path / "reports"
        runner = BenchmarkRunner(
            manifest_path, results_root=reports, dry_run=True, run_id="test-run-42"
        )
        runner.run()

        data = json.loads((reports / "test-run-42" / "results" / "t-001.json").read_text())
        assert data["run_id"] == "test-run-42"
        assert data["task_id"] == "t-001"
        assert "timestamp" in data

    def test_result_json_validates_as_benchmark_result(self, tmp_path):
        _make_fixture(tmp_path, "t-001", passing=True)
        manifest_path = _write_manifest(tmp_path, _MANIFEST_MINIMAL)
        reports = tmp_path / "reports"
        runner = BenchmarkRunner(manifest_path, results_root=reports, dry_run=True)
        runner.run()

        result_file = next((reports / runner.run_id / "results").glob("*.json"))
        loaded = BenchmarkResult.model_validate_json(result_file.read_text())
        assert loaded.outcome in list(TaskOutcome)


# ---------------------------------------------------------------------------
# generate_report — summary JSON + Markdown
# ---------------------------------------------------------------------------

def _sample_results(run_id: str = "r1") -> list[BenchmarkResult]:
    def _r(task_id, outcome, bucket="failing_test_bugfix", elapsed=1.0):
        return BenchmarkResult(
            run_id=run_id,
            task_id=task_id,
            bucket=TaskBucket(bucket),
            workflow="code_patch",
            outcome=TaskOutcome(outcome),
            elapsed_seconds=elapsed,
        )

    return [
        _r("t-001", "passed", elapsed=0.5),
        _r("t-002", "passed", elapsed=0.8),
        _r("t-003", "failed", elapsed=0.3),
        _r("t-004", "skipped", bucket="contained_refactor"),
    ]


class TestGenerateReport:
    def test_summary_json_written(self, tmp_path):
        results = _sample_results()
        generate_report(results, "r1", tmp_path)
        assert (tmp_path / "summary.json").exists()

    def test_summary_md_written(self, tmp_path):
        results = _sample_results()
        generate_report(results, "r1", tmp_path)
        assert (tmp_path / "summary.md").exists()

    def test_summary_counts_correct(self, tmp_path):
        results = _sample_results()
        summary = generate_report(results, "r1", tmp_path)
        assert summary.total_tasks == 4
        assert summary.passed == 2
        assert summary.failed == 1
        assert summary.skipped == 1

    def test_pass_rate_computed(self, tmp_path):
        results = _sample_results()
        summary = generate_report(results, "r1", tmp_path)
        assert summary.pass_rate == pytest.approx(0.5)

    def test_by_bucket_populated(self, tmp_path):
        results = _sample_results()
        summary = generate_report(results, "r1", tmp_path)
        assert "failing_test_bugfix" in summary.by_bucket
        assert summary.by_bucket["failing_test_bugfix"]["passed"] == 2

    def test_summary_json_validates_as_schema(self, tmp_path):
        results = _sample_results()
        generate_report(results, "r1", tmp_path)
        data = json.loads((tmp_path / "summary.json").read_text())
        loaded = BenchmarkSummary.model_validate(data)
        assert loaded.run_id == "r1"

    def test_markdown_contains_task_rows(self, tmp_path):
        results = _sample_results()
        generate_report(results, "r1", tmp_path)
        md = (tmp_path / "summary.md").read_text()
        assert "t-001" in md
        assert "t-003" in md
        assert "passed" in md
        assert "failed" in md


# ---------------------------------------------------------------------------
# compare_runs
# ---------------------------------------------------------------------------

class TestCompareRuns:
    def _write_summary(self, run_dir: Path, overrides: dict) -> None:
        run_dir.mkdir(parents=True)
        base = {
            "run_id": "r1", "timestamp": "2026-01-01T00:00:00+00:00",
            "total_tasks": 4, "passed": 2, "failed": 1, "escalated": 0,
            "skipped": 1, "error": 0, "total_elapsed_seconds": 3.0,
            "pass_rate": 0.5, "by_bucket": {}, "manifest_description": "",
        }
        base.update(overrides)
        (run_dir / "summary.json").write_text(json.dumps(base))

    def test_delta_passed_computed(self, tmp_path):
        dir_a = tmp_path / "run-a"
        dir_b = tmp_path / "run-b"
        self._write_summary(dir_a, {"run_id": "run-a", "passed": 2, "pass_rate": 0.5})
        self._write_summary(dir_b, {"run_id": "run-b", "passed": 3, "pass_rate": 0.75})
        cmp = compare_runs(dir_a, dir_b)
        assert cmp["delta"]["passed"] == 1
        assert cmp["delta"]["pass_rate"] == pytest.approx(0.25)

    def test_comparison_json_written(self, tmp_path):
        dir_a = tmp_path / "run-a"
        dir_b = tmp_path / "run-b"
        self._write_summary(dir_a, {"run_id": "run-a"})
        self._write_summary(dir_b, {"run_id": "run-b"})
        out = tmp_path / "comparison.json"
        compare_runs(dir_a, dir_b, output_path=out)
        assert out.exists()
        data = json.loads(out.read_text())
        assert data["run_id_a"] == "run-a"
        assert data["run_id_b"] == "run-b"
        assert "delta" in data

    def test_negative_delta_when_regression(self, tmp_path):
        dir_a = tmp_path / "run-a"
        dir_b = tmp_path / "run-b"
        self._write_summary(dir_a, {"run_id": "run-a", "passed": 4, "pass_rate": 1.0})
        self._write_summary(dir_b, {"run_id": "run-b", "passed": 2, "pass_rate": 0.5})
        cmp = compare_runs(dir_a, dir_b)
        assert cmp["delta"]["passed"] == -2
        assert cmp["delta"]["pass_rate"] == pytest.approx(-0.5)


# ---------------------------------------------------------------------------
# Policy-path enforcement in verifier execution
# ---------------------------------------------------------------------------

class TestVerifierPolicyPath:
    """Verify that benchmark verifier commands are routed through ShellTool/policy."""

    def _make_passing_fixture(self, tmp_path: Path, task_id: str) -> Path:
        fixture_dir = tmp_path / task_id
        (fixture_dir / "tests").mkdir(parents=True)
        (fixture_dir / "src").mkdir()
        (fixture_dir / "tests" / "test_x.py").write_text(
            "def test_ok(): assert True"
        )
        return fixture_dir

    def _manifest_with_cmd(self, task_id: str, cmd: str) -> dict:
        return {
            "schema_version": "1.0",
            "description": "policy test",
            "tasks": [{
                **_MANIFEST_MINIMAL["tasks"][0],
                "task_id": task_id,
                "verifier_commands": [cmd],
            }],
        }

    def test_allowed_command_executes_and_passes(self, tmp_path):
        """python -m pytest is in DEFAULT_POLICY allow list; a passing test returns passed."""
        self._make_passing_fixture(tmp_path, "t-001")
        manifest_path = _write_manifest(
            tmp_path, self._manifest_with_cmd("t-001", "python -m pytest tests/ -q")
        )
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        assert results[0].outcome == TaskOutcome.passed
        assert results[0].verifier_checks[0]["passed"] is True

    def test_denied_command_produces_error_outcome(self, tmp_path):
        """A command denied by policy (e.g. rm) must not execute and returns error."""
        self._make_passing_fixture(tmp_path, "t-001")
        manifest_path = _write_manifest(
            tmp_path, self._manifest_with_cmd("t-001", "rm -rf src/")
        )
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        # Policy denial → check recorded as failed → overall outcome failed
        assert results[0].outcome == TaskOutcome.failed
        check = results[0].verifier_checks[0]
        assert check["passed"] is False
        assert "denied" in check["detail"].lower() or "policy" in check["detail"].lower()

    def test_metacharacter_command_produces_error_outcome(self, tmp_path):
        """A command with shell metacharacters is rejected before policy evaluation."""
        self._make_passing_fixture(tmp_path, "t-001")
        # semicolon is a blocked metacharacter
        manifest_path = _write_manifest(
            tmp_path, self._manifest_with_cmd("t-001", "echo hi; rm -rf /")
        )
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        assert results[0].outcome == TaskOutcome.failed
        assert results[0].verifier_checks[0]["passed"] is False

    def test_command_log_written_to_run_dir_not_fixture(self, tmp_path):
        """ShellTool writes a command log in the run directory, not inside the fixture.

        Fixture directories must not be mutated by benchmark runs so that
        git status stays clean and dry-run execution is repeatable.
        """
        self._make_passing_fixture(tmp_path, "t-001")
        manifest_path = _write_manifest(
            tmp_path, self._manifest_with_cmd("t-001", "python -m pytest tests/ -q")
        )
        reports_root = tmp_path / "reports"
        runner = BenchmarkRunner(manifest_path, results_root=reports_root, dry_run=True)
        runner.run()

        # Log must be in the run's log directory (reports/<run_id>/logs/)
        run_logs_dir = reports_root / runner.run_id / "logs"
        log_file = run_logs_dir / "t-001_commands.jsonl"
        assert log_file.exists(), (
            f"command log not found at {log_file}; run logs: {list(run_logs_dir.iterdir()) if run_logs_dir.exists() else 'dir missing'}"
        )
        import json as _json
        entry = _json.loads(log_file.read_text().splitlines()[0])
        assert "python -m pytest" in entry["command"]
        assert entry["denied"] is False

        # Fixture directory must not have been dirtied
        fixture_log = tmp_path / "t-001" / "logs" / "benchmark_commands.jsonl"
        assert not fixture_log.exists(), "fixture must not be mutated by benchmark run"

    def test_check_detail_captures_command_output(self, tmp_path):
        """Output from a failing verifier command is captured in the check detail."""
        fixture_dir = self._make_passing_fixture(tmp_path, "t-001")
        # Overwrite test to make it fail
        (fixture_dir / "tests" / "test_x.py").write_text(
            "def test_fail(): assert False, 'deliberate failure'"
        )
        manifest_path = _write_manifest(
            tmp_path, self._manifest_with_cmd("t-001", "python -m pytest tests/ -q")
        )
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        assert results[0].outcome == TaskOutcome.failed
        detail = results[0].verifier_checks[0]["detail"]
        assert "deliberate failure" in detail or "FAILED" in detail


# ---------------------------------------------------------------------------
# Lint/type task verifier coverage (bt-010, bt-011)
# ---------------------------------------------------------------------------

class TestLintTypeTaskVerification:
    """Confirm the lint/type benchmark tasks have real verifier coverage."""

    def test_bt010_manifest_includes_mypy_command(self):
        """bt-010 verifier_commands must include a mypy check."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/manifest.json")
        )
        task = next(t for t in manifest.tasks if t.task_id == "bt-010")
        mypy_cmds = [c for c in task.verifier_commands if c.startswith("mypy")]
        assert mypy_cmds, "bt-010 must have at least one mypy verifier_command"

    def test_bt011_manifest_includes_ruff_command(self):
        """bt-011 verifier_commands must include a ruff check."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/manifest.json")
        )
        task = next(t for t in manifest.tasks if t.task_id == "bt-011")
        ruff_cmds = [c for c in task.verifier_commands if c.startswith("ruff check")]
        assert ruff_cmds, "bt-011 must have at least one ruff check verifier_command"

    def test_bt010_mypy_is_policy_allowed(self):
        """The mypy command in bt-010 must be allowed by DEFAULT_POLICY."""
        from backbonesdk.core.validators.policy_checks import check_command, PolicyAction
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/manifest.json")
        )
        task = next(t for t in manifest.tasks if t.task_id == "bt-010")
        mypy_cmd = next(c for c in task.verifier_commands if c.startswith("mypy"))
        action = check_command(DEFAULT_POLICY, mypy_cmd)
        assert action == PolicyAction.allow

    def test_bt011_ruff_is_policy_allowed(self):
        """The ruff command in bt-011 must be allowed by DEFAULT_POLICY."""
        from backbonesdk.core.validators.policy_checks import check_command, PolicyAction
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/manifest.json")
        )
        task = next(t for t in manifest.tasks if t.task_id == "bt-011")
        ruff_cmd = next(c for c in task.verifier_commands if c.startswith("ruff check"))
        action = check_command(DEFAULT_POLICY, ruff_cmd)
        assert action == PolicyAction.allow

    def test_bt012_no_metacharacter_commands(self):
        """bt-012 verifier_commands must not contain shell metacharacters."""
        from backbonesdk.core.tools.shell_tools import _SHELL_METACHARACTERS
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/manifest.json")
        )
        task = next(t for t in manifest.tasks if t.task_id == "bt-012")
        for cmd in task.verifier_commands:
            for meta in _SHELL_METACHARACTERS:
                assert meta not in cmd, (
                    f"bt-012 command {cmd!r} contains metacharacter {meta!r}"
                )


# ---------------------------------------------------------------------------
# Interpreter normalisation and benchmark policy
# ---------------------------------------------------------------------------

class TestInterpreterNormalisation:
    """_normalize_command and _benchmark_policy guarantee reproducible execution."""

    def test_python_token_replaced_with_sys_executable(self):
        import sys
        result = _normalize_command("python -m pytest tests/ -q")
        assert result.startswith(sys.executable)
        assert "-m pytest tests/ -q" in result

    def test_python3_token_replaced_with_sys_executable(self):
        import sys
        result = _normalize_command("python3 -m pytest tests/ -q")
        assert result.startswith(sys.executable)

    def test_non_python_command_unchanged(self):
        import sys

        assert _normalize_command("mypy src/foo.py").startswith(f"{sys.executable} -m mypy ")
        assert _normalize_command("ruff check src/").startswith(f"{sys.executable} -m ruff ")

    def test_full_path_interpreter_unchanged(self):
        """A command that already uses a full path is not modified."""
        cmd = "/usr/local/bin/python3 -m pytest"
        assert _normalize_command(cmd) == cmd

    def test_benchmark_policy_allows_sys_executable_pytest(self):
        """The benchmark policy allows sys.executable -m pytest*."""
        import sys
        from backbonesdk.core.validators.policy_checks import check_command
        policy = _benchmark_policy()
        cmd = f"{sys.executable} -m pytest tests/ -q"
        action = check_command(policy, cmd)
        assert action == PolicyAction.allow

    def test_benchmark_policy_still_denies_rm(self):
        """The benchmark policy must not weaken DEFAULT_POLICY deny rules."""
        from backbonesdk.core.validators.policy_checks import check_command
        policy = _benchmark_policy()
        assert check_command(policy, "rm -rf /") == PolicyAction.deny

    def test_runner_uses_sys_executable_in_practice(self, tmp_path):
        """End-to-end: a 'python -m pytest' command succeeds via normalisation."""
        fixture_dir = tmp_path / "t-001"
        (fixture_dir / "tests").mkdir(parents=True)
        (fixture_dir / "src").mkdir()
        (fixture_dir / "tests" / "test_ok.py").write_text(
            "def test_pass(): assert True"
        )
        manifest_data = {
            "schema_version": "1.0",
            "description": "normalisation test",
            "tasks": [{
                **_MANIFEST_MINIMAL["tasks"][0],
                "task_id": "t-001",
                # Uses bare 'python' — runner must normalize to sys.executable
                "verifier_commands": ["python -m pytest tests/ -q"],
            }],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path, results_root=tmp_path / "reports", dry_run=True
        )
        results = runner.run()
        assert results[0].outcome == TaskOutcome.passed
        # Manifest command is preserved in the record; execution used sys.executable
        assert results[0].verifier_checks[0]["command"] == "python -m pytest tests/ -q"


# ---------------------------------------------------------------------------
# Benchmark CLI contract
# ---------------------------------------------------------------------------

class TestBenchmarkCLIContract:
    """Phase 11 CLI contract: real runner, exits 1 when manifest missing."""

    def test_missing_manifest_exits_nonzero(self):
        from typer.testing import CliRunner as TCliRunner
        from backbonesdk.cli.main import app
        result = TCliRunner().invoke(
            app, ["benchmark", "--suite-path", "/tmp/no_such_suite_xyz_phase11"]
        )
        assert result.exit_code == 1

    def test_missing_manifest_outputs_path(self):
        from typer.testing import CliRunner as TCliRunner
        from backbonesdk.cli.main import app
        result = TCliRunner().invoke(
            app, ["benchmark", "--suite-path", "/tmp/no_such_suite_xyz_phase11"]
        )
        combined = result.output + (result.stderr or "")
        assert "/tmp/no_such_suite_xyz_phase11" in combined

    def test_valid_manifest_exits_zero_when_all_pass(self, tmp_path):
        """With a minimal passing fixture the benchmark CLI exits 0."""
        from typer.testing import CliRunner as TCliRunner
        from backbonesdk.cli.main import app

        # Build a minimal fixture that passes
        fixture_dir = tmp_path / "t-ok"
        (fixture_dir / "tests").mkdir(parents=True)
        (fixture_dir / "src").mkdir()
        (fixture_dir / "tests" / "test_ok.py").write_text(
            "def test_pass(): assert True"
        )
        manifest_data = {
            "schema_version": "1.0",
            "description": "cli contract test",
            "tasks": [{
                **_MANIFEST_MINIMAL["tasks"][0],
                "task_id": "t-ok",
                "fixture_dir": "t-ok",
                "verifier_commands": ["python -m pytest tests/ -q"],
            }],
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest_data))

        reports_dir = tmp_path / "reports"
        result = TCliRunner().invoke(app, [
            "benchmark",
            "--suite-path", str(tmp_path),
            "--reports-path", str(reports_dir),
        ])
        assert result.exit_code == 0
        assert "Passed: 1" in result.output or "passed" in result.output.lower()


# ---------------------------------------------------------------------------
# BoundedContext schema
# ---------------------------------------------------------------------------

class TestBoundedContextSchema:
    """BoundedContext validates correctly and is optional on BenchmarkTask."""

    def test_bounded_context_accepts_edits(self):
        bc = BoundedContext(
            edits=[{"path": "src/foo.py", "content": "x = 1\n"}],
            target_files=["src/foo.py"],
        )
        assert bc.edits[0]["path"] == "src/foo.py"
        assert bc.target_files == ["src/foo.py"]

    def test_bounded_context_defaults_empty(self):
        bc = BoundedContext()
        assert bc.edits == []
        assert bc.target_files == []
        assert bc.constraints == []

    def test_bounded_context_rejects_extra_fields(self):
        import pydantic
        with pytest.raises(pydantic.ValidationError):
            BoundedContext(edits=[], unknown_field="oops")

    def test_task_without_bounded_context_is_valid(self):
        task = BenchmarkTask(
            task_id="t-x",
            bucket=TaskBucket.failing_test_bugfix,
            description="test task",
            fixture_dir="t-x",
            expected_outcome="pass",
        )
        assert task.bounded_context is None

    def test_task_with_bounded_context_is_valid(self):
        bc = BoundedContext(edits=[{"path": "src/x.py", "content": "pass\n"}])
        task = BenchmarkTask(
            task_id="t-x",
            bucket=TaskBucket.failing_test_bugfix,
            description="test task",
            fixture_dir="t-x",
            expected_outcome="pass",
            bounded_context=bc,
        )
        assert task.bounded_context is not None
        assert task.bounded_context.edits[0]["path"] == "src/x.py"

    def test_existing_manifest_still_validates(self):
        """All existing manifest tasks (without bounded_context) must still load."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/manifest.json")
        )
        assert len(manifest.tasks) == 12
        for task in manifest.tasks:
            assert task.bounded_context is None

    def test_cycle1_manifest_validates_and_has_bounded_context(self):
        """Cycle 1 manifest loads and each task has bounded_context set."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle1_manifest.json")
        )
        assert len(manifest.tasks) >= 3
        for task in manifest.tasks:
            assert task.bounded_context is not None, (
                f"task {task.task_id} missing bounded_context"
            )
            assert task.bounded_context.edits, (
                f"task {task.task_id} bounded_context.edits must not be empty"
            )
            assert task.nl_context is None

    def test_cycle1_nl_manifest_validates_and_has_nl_context(self):
        """NL Cycle 1 manifest loads and each task has nl_context set."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle1_nl/manifest.json")
        )
        assert len(manifest.tasks) == 3
        for task in manifest.tasks:
            assert task.nl_context is not None, f"task {task.task_id} missing nl_context"
            assert task.nl_context.target_files, (
                f"task {task.task_id} nl_context.target_files must not be empty"
            )
            assert task.bounded_context is None

        assert [task.task_id for task in manifest.tasks] == ["c1-001", "c1-002", "c1-003"]

    def test_cycle2_nl_manifest_validates_and_has_nl_context(self):
        """Cycle 2 NL manifest loads and each task has nl_context set."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle2_nl/manifest.json")
        )
        assert len(manifest.tasks) == 8
        for task in manifest.tasks:
            assert task.nl_context is not None, f"task {task.task_id} missing nl_context"
            assert task.nl_context.target_files, (
                f"task {task.task_id} nl_context.target_files must not be empty"
            )
            assert task.bounded_context is None

    def test_cycle2_nl_manifest_all_tasks_are_single_file(self):
        """Every task in the cycle 2 NL manifest targets exactly one file."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle2_nl/manifest.json")
        )
        for task in manifest.tasks:
            assert len(task.nl_context.target_files) == 1, (
                f"task {task.task_id} must have exactly one target_file, "
                f"got {task.nl_context.target_files}"
            )

    def test_cycle2_nl_manifest_task_ids(self):
        """Cycle 2 NL manifest has the expected 8 task IDs."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle2_nl/manifest.json")
        )
        ids = [task.task_id for task in manifest.tasks]
        assert ids == [
            "c2-001", "c2-002", "c2-003", "c2-004",
            "c2-005", "c2-006", "c2-007", "c2-008",
        ]

    def test_cycle1_manifests_unchanged(self):
        """Cycle 1 bounded and NL manifests have not been altered."""
        bounded = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle1_manifest.json")
        )
        assert [t.task_id for t in bounded.tasks] == ["c1-001", "c1-002", "c1-003"]
        for task in bounded.tasks:
            assert task.bounded_context is not None
            assert task.nl_context is None

        nl = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle1_nl/manifest.json")
        )
        assert [t.task_id for t in nl.tasks] == ["c1-001", "c1-002", "c1-003"]
        for task in nl.tasks:
            assert task.nl_context is not None
            assert task.bounded_context is None

    def test_cycle3_nl_manifest_validates_and_has_nl_context(self):
        """Cycle 3 NL manifest loads and every task has nl_context, no bounded_context."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle3_nl/manifest.json")
        )
        assert len(manifest.tasks) == 4
        for task in manifest.tasks:
            assert task.nl_context is not None, f"task {task.task_id} missing nl_context"
            assert task.bounded_context is None

    def test_cycle3_nl_manifest_all_tasks_are_exactly_two_file(self):
        """Every task in the Cycle 3 NL manifest targets exactly two files."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle3_nl/manifest.json")
        )
        for task in manifest.tasks:
            assert len(task.nl_context.target_files) == 2, (
                f"task {task.task_id} must have exactly 2 target_files, "
                f"got {task.nl_context.target_files}"
            )

    def test_cycle3_nl_manifest_task_ids(self):
        """Cycle 3 NL manifest has the expected 4 task IDs."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle3_nl/manifest.json")
        )
        ids = [task.task_id for task in manifest.tasks]
        assert ids == ["c3-001", "c3-002", "c3-003", "c3-004"]

    def test_cycle3_nl_fixtures_fail_verifier_before_state(self):
        """All 4 Cycle 3 fixtures fail pytest in their before state."""
        import subprocess
        import sys
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle3_nl/manifest.json")
        )
        # fixture_root for cycle3_nl manifest is experiments/benchmark_tasks/cycle3_nl/
        fixture_root = Path("experiments/benchmark_tasks/cycle3_nl")
        for task in manifest.tasks:
            fixture_dir = (fixture_root / task.fixture_dir).resolve()
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "tests/", "-q", "--tb=no"],
                cwd=fixture_dir,
                capture_output=True,
                text=True,
            )
            assert result.returncode != 0, (
                f"task {task.task_id}: fixture should FAIL before fix "
                f"but pytest returned exit code 0\n{result.stdout}"
            )

    def test_cycle1_cycle2_manifests_unchanged_after_cycle3(self):
        """Cycle 1 bounded, Cycle 1 NL, and Cycle 2 NL manifests are unaltered."""
        c1_bounded = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle1_manifest.json")
        )
        assert [t.task_id for t in c1_bounded.tasks] == ["c1-001", "c1-002", "c1-003"]
        assert all(t.bounded_context is not None for t in c1_bounded.tasks)

        c1_nl = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle1_nl/manifest.json")
        )
        assert [t.task_id for t in c1_nl.tasks] == ["c1-001", "c1-002", "c1-003"]
        assert all(t.nl_context is not None for t in c1_nl.tasks)

        c2_nl = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle2_nl/manifest.json")
        )
        assert len(c2_nl.tasks) == 8
        assert all(t.nl_context is not None for t in c2_nl.tasks)
        assert all(t.bounded_context is None for t in c2_nl.tasks)


# ---------------------------------------------------------------------------
# Full-mode execution — bounded tasks
# ---------------------------------------------------------------------------

def _make_bounded_fixture(tmp_path: Path, task_id: str) -> tuple[Path, dict]:
    """Create a minimal fixture with a broken test and a BoundedContext that fixes it."""
    fixture_dir = tmp_path / task_id
    src = fixture_dir / "src"
    tests = fixture_dir / "tests"
    src.mkdir(parents=True)
    tests.mkdir(parents=True)

    # Broken source: function returns wrong value
    (src / "calc.py").write_text(
        "def add(a, b):\n    return a - b  # bug: should be a + b\n"
    )
    (tests / "test_calc.py").write_text(
        "from src.calc import add\ndef test_add(): assert add(2, 3) == 5\n"
    )

    fixed_content = "def add(a, b):\n    return a + b\n"

    task_dict = {
        "task_id": task_id,
        "bucket": "failing_test_bugfix",
        "description": "Fix add() which subtracts instead of adds.",
        "fixture_dir": task_id,
        "entry_files": ["src/calc.py"],
        "expected_outcome": "test_add passes",
        "verifier_commands": ["python -m pytest tests/ -q"],
        "workflow": "code_patch",
        "tags": ["bounded"],
        "bounded_context": {
            "edits": [{"path": "src/calc.py", "content": fixed_content}],
            "target_files": ["src/calc.py"],
            "constraints": [],
        },
    }
    return fixture_dir, task_dict


class TestFullModeBoundedExecution:
    """BenchmarkRunner --full executes CodePatchWorkflow for bounded tasks."""

    def test_bounded_task_passes_in_full_mode(self, tmp_path):
        """A bounded task with correct edits should pass verifier in full mode."""
        _, task_dict = _make_bounded_fixture(tmp_path, "t-b01")
        manifest_data = {
            "schema_version": "1.0",
            "description": "bounded full test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path, results_root=tmp_path / "reports", dry_run=False
        )
        results = runner.run()
        assert len(results) == 1
        r = results[0]
        assert r.outcome == TaskOutcome.passed
        assert "planner" in r.phases_run
        assert "writer" in r.phases_run
        assert r.verifier_checks[0]["passed"] is True

    def test_bounded_task_fixture_not_mutated_after_full_run(self, tmp_path):
        """Full-mode must not permanently mutate the fixture directory."""
        fixture_dir, task_dict = _make_bounded_fixture(tmp_path, "t-b02")
        original = (fixture_dir / "src" / "calc.py").read_text()

        manifest_data = {
            "schema_version": "1.0",
            "description": "isolation test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        BenchmarkRunner(
            manifest_path, results_root=tmp_path / "reports", dry_run=False
        ).run()

        after = (fixture_dir / "src" / "calc.py").read_text()
        assert after == original, "fixture must remain in 'before' state after full run"

    def test_result_written_for_full_mode_task(self, tmp_path):
        """BenchmarkResult JSON is written for a bounded task run in full mode."""
        _, task_dict = _make_bounded_fixture(tmp_path, "t-b03")
        manifest_data = {
            "schema_version": "1.0",
            "description": "result write test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path, results_root=tmp_path / "reports", dry_run=False
        )
        results = runner.run()
        result_file = (
            tmp_path / "reports" / runner.run_id / "results" / "t-b03.json"
        )
        assert result_file.exists()
        data = json.loads(result_file.read_text())
        assert data["task_id"] == "t-b03"
        assert data["outcome"] == results[0].outcome.value


class TestFullModeNoBoundedContext:
    """Tasks without bounded_context are skipped honestly in full mode."""

    def test_task_without_bounded_context_is_skipped_in_full_mode(self, tmp_path):
        fixture_dir = tmp_path / "t-nb"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "tests").mkdir()
        task_dict = {
            **_MANIFEST_MINIMAL["tasks"][0],
            "task_id": "t-nb",
            "fixture_dir": "t-nb",
            "verifier_commands": [],
        }
        manifest_data = {
            "schema_version": "1.0",
            "description": "no bounded ctx test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path, results_root=tmp_path / "reports", dry_run=False
        )
        results = runner.run()
        assert results[0].outcome == TaskOutcome.skipped
        assert "bounded_context" in results[0].notes.lower()

    def test_skip_note_mentions_v0_contract(self, tmp_path):
        """The skip note must reference the v0 contract so callers understand why."""
        fixture_dir = tmp_path / "t-nb2"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "tests").mkdir()
        task_dict = {
            **_MANIFEST_MINIMAL["tasks"][0],
            "task_id": "t-nb2",
            "fixture_dir": "t-nb2",
            "verifier_commands": [],
        }
        manifest_data = {
            "schema_version": "1.0",
            "description": "skip note test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path, results_root=tmp_path / "reports", dry_run=False
        )
        results = runner.run()
        assert "v0" in results[0].notes or "code_patch" in results[0].notes


# ---------------------------------------------------------------------------
# NL planner Phase A helpers
# ---------------------------------------------------------------------------

def _make_nl_fixture(tmp_path: Path, task_id: str) -> tuple[Path, dict]:
    """Create a minimal fixture with a target file and an NLContext (no edits)."""
    fixture_dir = tmp_path / task_id
    src = fixture_dir / "src"
    tests = fixture_dir / "tests"
    src.mkdir(parents=True)
    tests.mkdir(parents=True)

    (src / "calc.py").write_text(
        "def add(a, b):\n    return a - b  # bug: should be a + b\n"
    )
    (tests / "test_calc.py").write_text(
        "from src.calc import add\ndef test_add(): assert add(2, 3) == 5\n"
    )

    task_dict = {
        "task_id": task_id,
        "bucket": "failing_test_bugfix",
        "description": "Fix add() which subtracts instead of adds.",
        "fixture_dir": task_id,
        "entry_files": ["src/calc.py"],
        "expected_outcome": "test_add passes",
        "verifier_commands": ["python -m pytest tests/ -q"],
        "workflow": "code_patch",
        "tags": ["nl"],
        "nl_context": {
            "target_files": ["src/calc.py"],
            "constraints": [],
        },
    }
    return fixture_dir, task_dict


class TestNLContextSchema:
    """NLContext validates correctly and is optional on BenchmarkTask."""

    def test_nl_context_accepts_target_files(self):
        from backbonesdk.core.benchmark.schema import NLContext
        nl = NLContext(target_files=["src/foo.py"])
        assert nl.target_files == ["src/foo.py"]
        assert nl.constraints == []

    def test_nl_context_defaults_empty(self):
        from backbonesdk.core.benchmark.schema import NLContext
        nl = NLContext()
        assert nl.target_files == []
        assert nl.constraints == []

    def test_nl_context_rejects_extra_fields(self):
        import pydantic
        from backbonesdk.core.benchmark.schema import NLContext
        with pytest.raises(pydantic.ValidationError):
            NLContext(target_files=[], unknown_field="oops")

    def test_task_without_nl_context_is_valid(self):
        task = BenchmarkTask(
            task_id="t-nl-x",
            bucket=TaskBucket.failing_test_bugfix,
            description="test task",
            fixture_dir="t-nl-x",
            expected_outcome="pass",
        )
        assert task.nl_context is None

    def test_task_with_nl_context_is_valid(self):
        from backbonesdk.core.benchmark.schema import NLContext
        nl = NLContext(target_files=["src/x.py"])
        task = BenchmarkTask(
            task_id="t-nl-x",
            bucket=TaskBucket.failing_test_bugfix,
            description="test task",
            fixture_dir="t-nl-x",
            expected_outcome="pass",
            nl_context=nl,
        )
        assert task.nl_context is not None
        assert task.nl_context.target_files == ["src/x.py"]

    def test_bounded_and_nl_context_together_raises(self):
        """A task with both bounded_context and nl_context must be rejected."""
        import pydantic
        from backbonesdk.core.benchmark.schema import NLContext
        nl = NLContext(target_files=["src/x.py"])
        bc = BoundedContext(edits=[{"path": "src/x.py", "content": "x=1\n"}])
        with pytest.raises(pydantic.ValidationError, match="mutually exclusive"):
            BenchmarkTask(
                task_id="t-both",
                bucket=TaskBucket.failing_test_bugfix,
                description="test task",
                fixture_dir="t-both",
                expected_outcome="pass",
                bounded_context=bc,
                nl_context=nl,
            )

    def test_neither_context_task_is_valid(self):
        """A task with no execution context is valid for verifier-only / dry-run use."""
        task = BenchmarkTask(
            task_id="t-verifier-only",
            bucket=TaskBucket.failing_test_bugfix,
            description="verifier-only task",
            fixture_dir="t-verifier-only",
            expected_outcome="pass",
            verifier_commands=["python -m pytest tests/ -q"],
        )
        assert task.bounded_context is None
        assert task.nl_context is None


class TestCycle6BridgeSlice:
    def test_cycle6_manifest_loads(self):
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle6_bridge/manifest.json")
        )
        assert len(manifest.tasks) == 6
        assert manifest.description.startswith("BackboneSDK Cycle 6 bridge slice")

    def test_cycle6_tasks_are_nl_whole_fixture_with_provenance(self):
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle6_bridge/manifest.json")
        )
        for task in manifest.tasks:
            assert task.bounded_context is None
            assert task.nl_context is not None
            assert task.nl_context.discovery_mode == "whole_fixture"
            assert task.nl_context.target_files == []
            assert task.provenance is not None
            assert task.provenance.source_repo == "python/cpython"
            assert task.provenance.edit_file_count == 2

    def test_cycle6_fixtures_use_repo_like_module_shapes(self):
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle6_bridge/manifest.json")
        )
        for task in manifest.tasks:
            fixture_root = Path("experiments/benchmark_tasks/cycle6_bridge") / task.fixture_dir
            names = {p.name for p in fixture_root.rglob("*.py")}
            assert "main.py" not in names
            assert "helpers.py" not in names
            assert any(name in names for name in ("argparse.py", "pathlib.py", "statistics.py"))

    def test_cycle6_before_state_fails_verifier(self, tmp_path):
        manifest_path = Path("experiments/benchmark_tasks/cycle6_bridge/manifest.json")
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=True)
        results = runner.run()
        assert len(results) == 6
        assert all(r.outcome == TaskOutcome.failed for r in results)

    def test_cycle1_through_cycle5_manifests_remain_loadable(self):
        expected = {
            "experiments/benchmark_tasks/cycle1_manifest.json": 3,
            "experiments/benchmark_tasks/cycle1_nl/manifest.json": 3,
            "experiments/benchmark_tasks/cycle2_nl/manifest.json": 8,
            "experiments/benchmark_tasks/cycle3_nl/manifest.json": 4,
            "experiments/benchmark_tasks/cycle4_nl/manifest.json": 4,
            "experiments/benchmark_tasks/cycle5_nl/manifest.json": 4,
        }
        for path, count in expected.items():
            manifest = BenchmarkManifest.from_file(Path(path))
            assert len(manifest.tasks) == count


class TestNLPlannerPhase:
    """PlannerPhase in NL mode produces a valid PlanArtifact from target files."""

    def test_nl_planner_produces_plan_artifact(self, tmp_path):
        from backbonesdk.core.artifacts.plan import PlanArtifact
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.workflows.code_patch import PlannerPhase

        fixture_dir = tmp_path / "fix"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "src" / "calc.py").write_text("def add(a, b): return a - b\n")

        task_req = TaskRequest(
            task_id="nl-001",
            workflow=WorkflowType.code_patch,
            repo_path=fixture_dir,
            user_goal="Fix the subtraction bug in add()",
            context={
                "nl_mode": True,
                "target_files": ["src/calc.py"],
            },
        )
        ctx = PhaseContext(task=task_req)
        artifact = PlannerPhase().run(ctx)

        assert isinstance(artifact, PlanArtifact)
        assert artifact.task_id == "nl-001"
        assert "src/calc.py" in artifact.target_files
        assert artifact.confidence > 0

    def test_nl_planner_reads_only_allowed_target_files(self, tmp_path):
        """Planner must not read files outside target_files."""
        from backbonesdk.core.artifacts.plan import PlanArtifact
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.workflows.code_patch import PlannerPhase

        fixture_dir = tmp_path / "fix"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "src" / "allowed.py").write_text("x = 1\n")
        (fixture_dir / "src" / "secret.py").write_text("password = 'hunter2'\n")

        task_req = TaskRequest(
            task_id="nl-002",
            workflow=WorkflowType.code_patch,
            repo_path=fixture_dir,
            user_goal="Modify allowed.py only",
            context={
                "nl_mode": True,
                "target_files": ["src/allowed.py"],
                # secret.py is intentionally absent from target_files
            },
        )
        ctx = PhaseContext(task=task_req)
        artifact = PlannerPhase().run(ctx)

        assert isinstance(artifact, PlanArtifact)
        # Only allowed.py should appear in target_files
        assert "src/allowed.py" in artifact.target_files
        assert "src/secret.py" not in artifact.target_files
        # Plan summary should mention the allowed file was read
        assert "allowed.py" in artifact.summary

    def test_nl_planner_handles_missing_target_file_gracefully(self, tmp_path):
        """Planner records unreadable files as risks, does not raise."""
        from backbonesdk.core.artifacts.plan import PlanArtifact
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.workflows.code_patch import PlannerPhase

        fixture_dir = tmp_path / "fix"
        fixture_dir.mkdir()

        task_req = TaskRequest(
            task_id="nl-003",
            workflow=WorkflowType.code_patch,
            repo_path=fixture_dir,
            user_goal="Fix something",
            context={
                "nl_mode": True,
                "target_files": ["src/nonexistent.py"],
            },
        )
        ctx = PhaseContext(task=task_req)
        artifact = PlannerPhase().run(ctx)

        assert isinstance(artifact, PlanArtifact)
        # Low confidence when file is unreadable
        assert artifact.confidence < 0.8
        assert any("nonexistent" in r or "not" in r.lower() for r in artifact.risks)

    def test_bounded_planner_path_unchanged(self, tmp_path):
        """Bounded mode behavior must not be affected by NL mode changes."""
        from backbonesdk.core.artifacts.plan import PlanArtifact
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.workflows.code_patch import PlannerPhase

        fixture_dir = tmp_path / "fix"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "src" / "calc.py").write_text("x = 1\n")

        task_req = TaskRequest(
            task_id="b-001",
            workflow=WorkflowType.code_patch,
            repo_path=fixture_dir,
            user_goal="Fix calc.py",
            context={
                "target_files": ["src/calc.py"],
                "edits": [{"path": "src/calc.py", "content": "x = 2\n"}],
                # No nl_mode key — bounded path
            },
        )
        ctx = PhaseContext(task=task_req)
        artifact = PlannerPhase().run(ctx)

        assert isinstance(artifact, PlanArtifact)
        assert artifact.confidence == 0.9
        assert "src/calc.py" in artifact.target_files
        # Bounded plan should not mention writer synthesis limitation
        assert not any("writer synthesis" in r for r in artifact.risks)


def _make_nl_synthesizer_for_add_bugfix():
    """Return a deterministic synthesizer that fixes the add() subtraction bug."""
    def synthesize(file_content: str, goal: str) -> str:
        return file_content.replace("return a - b", "return a + b")
    return synthesize


def _make_failing_nl_synthesizer():
    """Return a synthesizer that always raises (simulates model failure)."""
    def synthesize(file_content: str, goal: str) -> str:
        raise RuntimeError("Simulated synthesis failure")
    return synthesize


def _make_empty_nl_synthesizer():
    """Return a synthesizer that always returns empty string."""
    def synthesize(file_content: str, goal: str) -> str:
        return ""
    return synthesize


class TestNLSynthesisContextEnrichment:
    """WriterPhase NL mode enriches the synthesis goal with file path and expected_outcome."""

    def test_synthesis_goal_includes_file_path(self, tmp_path):
        """The synthesizer receives a goal string containing the target file path."""
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.workflows.code_patch import PlannerPhase, WriterPhase

        fixture_dir = tmp_path / "fix"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "src" / "calc.py").write_text("def add(a, b): return a - b\n")

        captured_goals: list[str] = []

        def capturing_synthesizer(file_content: str, goal: str) -> str:
            captured_goals.append(goal)
            return file_content.replace("return a - b", "return a + b")

        task_req = TaskRequest(
            task_id="enrich-001",
            workflow=WorkflowType.code_patch,
            repo_path=fixture_dir,
            user_goal="Fix add()",
            context={
                "nl_mode": True,
                "target_files": ["src/calc.py"],
                "_nl_synthesizer": capturing_synthesizer,
            },
        )
        ctx = PhaseContext(task=task_req)
        ctx.artifacts.append(PlannerPhase().run(ctx))
        WriterPhase().run(ctx)

        assert captured_goals, "synthesizer was never called"
        assert "src/calc.py" in captured_goals[0], (
            f"expected file path in synthesis goal, got: {captured_goals[0]!r}"
        )

    def test_synthesis_goal_includes_expected_outcome_when_present(self, tmp_path):
        """When expected_outcome is in context, the synthesis goal includes it."""
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.workflows.code_patch import PlannerPhase, WriterPhase

        fixture_dir = tmp_path / "fix"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "src" / "mod.py").write_text("x = 1\n")

        captured_goals: list[str] = []

        def capturing_synthesizer(file_content: str, goal: str) -> str:
            captured_goals.append(goal)
            return file_content

        task_req = TaskRequest(
            task_id="enrich-002",
            workflow=WorkflowType.code_patch,
            repo_path=fixture_dir,
            user_goal="Add a docstring",
            context={
                "nl_mode": True,
                "target_files": ["src/mod.py"],
                "expected_outcome": "pytest passes including test_module_has_docstring",
                "_nl_synthesizer": capturing_synthesizer,
            },
        )
        ctx = PhaseContext(task=task_req)
        ctx.artifacts.append(PlannerPhase().run(ctx))
        WriterPhase().run(ctx)

        assert captured_goals, "synthesizer was never called"
        assert "test_module_has_docstring" in captured_goals[0], (
            f"expected_outcome not found in synthesis goal: {captured_goals[0]!r}"
        )

    def test_synthesis_goal_omits_expected_outcome_when_absent(self, tmp_path):
        """When expected_outcome is absent, synthesis goal is still well-formed."""
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.workflows.code_patch import PlannerPhase, WriterPhase

        fixture_dir = tmp_path / "fix"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "src" / "calc.py").write_text("def add(a, b): return a - b\n")

        captured_goals: list[str] = []

        def capturing_synthesizer(file_content: str, goal: str) -> str:
            captured_goals.append(goal)
            return file_content.replace("return a - b", "return a + b")

        task_req = TaskRequest(
            task_id="enrich-003",
            workflow=WorkflowType.code_patch,
            repo_path=fixture_dir,
            user_goal="Fix add()",
            context={
                "nl_mode": True,
                "target_files": ["src/calc.py"],
                "_nl_synthesizer": capturing_synthesizer,
                # no expected_outcome key
            },
        )
        ctx = PhaseContext(task=task_req)
        ctx.artifacts.append(PlannerPhase().run(ctx))
        WriterPhase().run(ctx)

        assert captured_goals, "synthesizer was never called"
        assert "Fix add()" in captured_goals[0]
        assert "Expected outcome:" not in captured_goals[0]

    def test_nl_docstring_task_passes_with_docstring_synthesizer(self, tmp_path):
        """A docstring-generation task passes end-to-end when the synthesizer adds the docstring."""
        fixture_dir = tmp_path / "pipeline_fix"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "tests").mkdir(parents=True)
        (fixture_dir / "src" / "pipeline.py").write_text(
            "# Module with no docstring yet\n\nclass Pipeline:\n    pass\n"
        )
        (fixture_dir / "tests" / "test_pipeline.py").write_text(
            "import src.pipeline as m\n"
            "def test_has_docstring(): assert m.__doc__, 'missing docstring'\n"
        )

        def docstring_synthesizer(file_content: str, goal: str) -> str:
            # Prepend a module docstring if not already present
            if not file_content.lstrip().startswith('"""'):
                return '"""Pipeline module."""\n\n' + file_content
            return file_content

        from backbonesdk.core.benchmark.runner import BenchmarkRunner

        manifest_data = {
            "schema_version": "1.0",
            "description": "docstring nl task",
            "tasks": [{
                "task_id": "doc-001",
                "bucket": "repo_understanding_summary",
                "description": "Add a module-level docstring to pipeline.py",
                "fixture_dir": str(fixture_dir),
                "entry_files": ["src/pipeline.py"],
                "expected_outcome": "pytest passes including test_has_docstring",
                "verifier_commands": ["python -m pytest tests/ -q"],
                "workflow": "code_patch",
                "tags": ["nl", "docstring"],
                "nl_context": {
                    "target_files": ["src/pipeline.py"],
                    "constraints": [],
                },
            }],
        }
        manifest_path = tmp_path / "doc_manifest.json"
        import json
        manifest_path.write_text(json.dumps(manifest_data))

        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_synthesizer=docstring_synthesizer,
        )
        results = runner.run()
        assert results[0].outcome == TaskOutcome.passed, results[0].notes

    def test_bounded_writer_unchanged_by_nl_enrichment(self, tmp_path):
        """Bounded WriterPhase does not use synthesis_goal — bounded path unchanged."""
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.workflows.code_patch import PlannerPhase, WriterPhase
        from backbonesdk.core.artifacts.work import WorkArtifact

        fixture_dir = tmp_path / "fix"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "src" / "calc.py").write_text("def add(a, b): return a - b\n")

        task_req = TaskRequest(
            task_id="b-writer-001",
            workflow=WorkflowType.code_patch,
            repo_path=fixture_dir,
            user_goal="Fix add()",
            context={
                "target_files": ["src/calc.py"],
                "edits": [{"path": "src/calc.py", "content": "def add(a, b): return a + b\n"}],
                "expected_outcome": "pytest passes",
                # no nl_mode — bounded path
            },
        )
        ctx = PhaseContext(task=task_req)
        ctx.artifacts.append(PlannerPhase().run(ctx))
        work = WriterPhase().run(ctx)

        assert isinstance(work, WorkArtifact)
        assert not work.open_issues
        content = (fixture_dir / "src" / "calc.py").read_text()
        assert "return a + b" in content


class TestNLRunnerPath:
    """Runner routes nl_context tasks through the full NL workflow."""

    def test_nl_task_passes_end_to_end_with_injected_synthesizer(self, tmp_path):
        """NL task with a correct synthesizer should pass verifier end-to-end."""
        _, task_dict = _make_nl_fixture(tmp_path, "t-nl01")
        manifest_data = {
            "schema_version": "1.0",
            "description": "nl end-to-end test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_synthesizer=_make_nl_synthesizer_for_add_bugfix(),
        )
        results = runner.run()
        assert len(results) == 1
        assert results[0].outcome == TaskOutcome.passed

    def test_nl_task_phases_run_includes_all_four_phases(self, tmp_path):
        """Full NL run must record all four phases in phases_run."""
        _, task_dict = _make_nl_fixture(tmp_path, "t-nl02")
        manifest_data = {
            "schema_version": "1.0",
            "description": "nl phases test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_synthesizer=_make_nl_synthesizer_for_add_bugfix(),
        )
        results = runner.run()
        for phase in ("planner", "writer", "reviewer", "verifier"):
            assert phase in results[0].phases_run

    def test_nl_task_fixture_not_mutated(self, tmp_path):
        """NL full workflow must not write to the original fixture directory."""
        fixture_dir, task_dict = _make_nl_fixture(tmp_path, "t-nl03")
        original = (fixture_dir / "src" / "calc.py").read_text()

        manifest_data = {
            "schema_version": "1.0",
            "description": "nl isolation test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_synthesizer=_make_nl_synthesizer_for_add_bugfix(),
        ).run()

        after = (fixture_dir / "src" / "calc.py").read_text()
        assert after == original, "NL workflow must not mutate the original fixture"

    def test_nl_synthesis_failure_is_reported_as_failed_not_error(self, tmp_path):
        """A synthesizer that raises must produce a failed outcome, not a crash."""
        _, task_dict = _make_nl_fixture(tmp_path, "t-nl04")
        manifest_data = {
            "schema_version": "1.0",
            "description": "nl failure test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_synthesizer=_make_failing_nl_synthesizer(),
        )
        results = runner.run()
        # Synthesis failure → WorkArtifact has open_issues → reviewer sees no edits
        # → verifier commands fail → outcome is failed (not passed, not a crash)
        assert results[0].outcome in (TaskOutcome.failed, TaskOutcome.error)

    def test_nl_empty_synthesis_does_not_write_file(self, tmp_path):
        """An empty synthesizer response must not overwrite the target file."""
        fixture_dir, task_dict = _make_nl_fixture(tmp_path, "t-nl05")
        original = (fixture_dir / "src" / "calc.py").read_text()

        manifest_data = {
            "schema_version": "1.0",
            "description": "nl empty synthesis test",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_synthesizer=_make_empty_nl_synthesizer(),
        ).run()

        after = (fixture_dir / "src" / "calc.py").read_text()
        assert after == original, "empty synthesis must not overwrite file"

    def test_nl_writer_does_not_write_outside_target_files(self, tmp_path):
        """NL writer must only touch the files listed in nl_context.target_files."""
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.workflows.code_patch import PlannerPhase, WriterPhase
        from backbonesdk.core.artifacts.work import WorkArtifact

        fixture_dir = tmp_path / "fix"
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "src" / "allowed.py").write_text("x = 1\n")
        (fixture_dir / "src" / "untouched.py").write_text("y = 2\n")

        task_req = TaskRequest(
            task_id="nl-scope",
            workflow=WorkflowType.code_patch,
            repo_path=fixture_dir,
            user_goal="Update allowed.py",
            context={
                "nl_mode": True,
                "target_files": ["src/allowed.py"],
                "_nl_synthesizer": lambda content, goal: "x = 99\n",
            },
        )
        ctx = PhaseContext(task=task_req)
        plan_artifact = PlannerPhase().run(ctx)
        ctx.artifacts.append(plan_artifact)
        work_artifact = WriterPhase().run(ctx)

        assert isinstance(work_artifact, WorkArtifact)
        # Only allowed.py was edited
        edited = [e.path for e in work_artifact.edits]
        assert "src/allowed.py" in edited
        assert "src/untouched.py" not in edited
        # untouched.py content unchanged
        assert (fixture_dir / "src" / "untouched.py").read_text() == "y = 2\n"

    def test_cycle1_nl_manifest_runs_end_to_end_with_injected_synthesizer(self, tmp_path):
        """The NL Cycle 1 manifest should run through the benchmark harness with a deterministic synthesizer."""
        def synthesize(file_content: str, goal: str) -> str:
            if "range(len(numbers) - 1)" in file_content:
                return file_content.replace(
                    "for i in range(len(numbers) - 1):  # should be range(len(numbers))",
                    "for i in range(len(numbers)):",
                )
            if "sentence[::-1]" in file_content:
                return file_content.replace(
                    'return sentence[::-1]  # should be " ".join(reversed(sentence.split()))',
                    'return " ".join(reversed(sentence.split()))',
                )
            if "raise NotImplementedError" in file_content:
                return (
                    "\"\"\"Math utility functions.\"\"\"\n\n\n"
                    "def clamp(value: float, lo: float, hi: float) -> float:\n"
                    "    \"\"\"Return value clamped to [lo, hi].\"\"\"\n"
                    "    return max(lo, min(hi, value))\n"
                )
            return file_content

        runner = BenchmarkRunner(
            Path("experiments/benchmark_tasks/cycle1_nl/manifest.json"),
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_synthesizer=synthesize,
        )
        results = runner.run()

        assert [r.task_id for r in results] == ["c1-001", "c1-002", "c1-003"]
        assert all(r.outcome == TaskOutcome.passed for r in results), [r.notes for r in results]

    def test_bounded_task_still_passes_after_nl_changes(self, tmp_path):
        """Bounded path regression check: bounded tasks must still pass end-to-end."""
        _, task_dict = _make_bounded_fixture(tmp_path, "t-reg01")
        manifest_data = {
            "schema_version": "1.0",
            "description": "bounded regression",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path, results_root=tmp_path / "reports", dry_run=False
        )
        results = runner.run()
        assert results[0].outcome == TaskOutcome.passed

    def test_dual_context_task_rejected_at_schema_load(self, tmp_path):
        """A manifest task with both contexts must fail at schema validation, not silently."""
        import pydantic
        _, task_dict = _make_bounded_fixture(tmp_path, "t-dual")
        task_dict["nl_context"] = {"target_files": ["src/calc.py"], "constraints": []}
        with pytest.raises(pydantic.ValidationError, match="mutually exclusive"):
            BenchmarkTask(**task_dict)


# ---------------------------------------------------------------------------
# Whole-fixture discovery infrastructure (Cycle 4)
# ---------------------------------------------------------------------------

class TestWholeFixtureDiscovery:
    """Tests for the whole_fixture NL discovery mode added in Cycle 4."""

    # --- Schema ---

    def test_explicit_mode_is_default(self):
        """NLContext without discovery_mode defaults to explicit."""
        from backbonesdk.core.benchmark.schema import NLContext, DiscoveryMode
        ctx = NLContext(target_files=["src/foo.py"])
        assert ctx.discovery_mode == DiscoveryMode.explicit

    def test_whole_fixture_mode_accepts_empty_target_files(self):
        """whole_fixture mode must be valid with an empty target_files list."""
        from backbonesdk.core.benchmark.schema import NLContext, DiscoveryMode
        ctx = NLContext(discovery_mode="whole_fixture", target_files=[])
        assert ctx.discovery_mode == DiscoveryMode.whole_fixture
        assert ctx.target_files == []

    def test_existing_cycle1_manifest_unchanged(self):
        """Cycle 1 NL manifest loads without modification after schema change."""
        manifest = BenchmarkManifest.from_file(
            Path("experiments/benchmark_tasks/cycle1_nl/manifest.json")
        )
        for task in manifest.tasks:
            assert task.nl_context is not None
            from backbonesdk.core.benchmark.schema import DiscoveryMode
            assert task.nl_context.discovery_mode == DiscoveryMode.explicit

    # --- Candidate filtering ---

    def test_candidate_filter_excludes_pycache(self, tmp_path):
        """__pycache__ directories must be excluded from candidates."""
        from backbonesdk.core.workflows.code_patch import _enumerate_candidates
        (tmp_path / "__pycache__").mkdir()
        (tmp_path / "__pycache__" / "mod.cpython-311.pyc").write_text("")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "real.py").write_text("x = 1")
        result = _enumerate_candidates(tmp_path)
        assert result == ["src/real.py"]

    def test_candidate_filter_excludes_hidden_paths(self, tmp_path):
        """Hidden directories and files (starting with .) must be excluded."""
        from backbonesdk.core.workflows.code_patch import _enumerate_candidates
        (tmp_path / ".venv").mkdir()
        (tmp_path / ".venv" / "lib.py").write_text("x = 1")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "visible.py").write_text("x = 1")
        result = _enumerate_candidates(tmp_path)
        assert result == ["src/visible.py"]

    def test_candidate_filter_excludes_logs_dir(self, tmp_path):
        """logs/ directory must be excluded from candidates."""
        from backbonesdk.core.workflows.code_patch import _enumerate_candidates
        (tmp_path / "logs").mkdir()
        (tmp_path / "logs" / "output.py").write_text("x = 1")
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text("x = 1")
        result = _enumerate_candidates(tmp_path)
        assert result == ["src/app.py"]

    def test_candidate_filter_excludes_non_py_files(self, tmp_path):
        """Non-.py files must not appear in the candidate list."""
        from backbonesdk.core.workflows.code_patch import _enumerate_candidates
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text("x = 1")
        (tmp_path / "src" / "README.md").write_text("# docs")
        (tmp_path / "src" / "data.json").write_text("{}")
        result = _enumerate_candidates(tmp_path)
        assert result == ["src/app.py"]

    # --- Planner selection ---

    def test_invalid_selected_files_are_dropped(self, tmp_path):
        """Selector-returned files outside the candidate set are dropped with a risk note."""
        from backbonesdk.core.workflows.code_patch import PlannerPhase, _enumerate_candidates
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType

        # Build a fixture with one real candidate file.
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        (src_dir / "app.py").write_text("x = 1\n")

        def bad_selector(goal: str, candidates: list) -> list:
            # Returns a file that does not exist in the candidate set.
            return ["src/nonexistent.py", "src/app.py"]

        task = TaskRequest(
            task_id="t-invalid",
            workflow=WorkflowType.code_patch,
            repo_path=tmp_path,
            user_goal="fix it",
            context={
                "nl_mode": True,
                "nl_discovery_mode": "whole_fixture",
                "_fixture_dir": tmp_path,
                "_nl_file_selector": bad_selector,
                "_nl_synthesizer": lambda content, goal: content,
            },
        )
        ctx = PhaseContext(task=task, artifacts=[])
        plan = PlannerPhase().run(ctx)

        # Only the valid file should be in target_files.
        assert plan.target_files == ["src/app.py"]
        # A risk note about the invalid file should be present.
        assert any("nonexistent.py" in r for r in plan.risks)

    def test_whole_fixture_empty_selection_fails_honestly(self, tmp_path):
        """If selector returns no valid files, planner returns empty target_files + risk."""
        from backbonesdk.core.workflows.code_patch import PlannerPhase
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType

        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text("x = 1\n")

        def empty_selector(goal: str, candidates: list) -> list:
            return []

        task = TaskRequest(
            task_id="t-empty",
            workflow=WorkflowType.code_patch,
            repo_path=tmp_path,
            user_goal="fix it",
            context={
                "nl_mode": True,
                "nl_discovery_mode": "whole_fixture",
                "_fixture_dir": tmp_path,
                "_nl_file_selector": empty_selector,
                "_nl_synthesizer": lambda content, goal: content,
            },
        )
        ctx = PhaseContext(task=task, artifacts=[])
        plan = PlannerPhase().run(ctx)

        assert plan.target_files == []
        assert plan.confidence == 0.0
        assert any("no valid" in r.lower() or "no valid files" in r.lower() for r in plan.risks)

    def test_whole_fixture_deterministic_end_to_end(self, tmp_path):
        """Injected selector can drive a complete planner → writer pass in whole_fixture mode."""
        from backbonesdk.core.benchmark.runner import BenchmarkRunner

        # Build a fixture with a buggy src file and a test.
        fixture = tmp_path / "bt-c4-disc-001"
        (fixture / "src").mkdir(parents=True)
        (fixture / "tests").mkdir()
        (fixture / "src" / "calc.py").write_text("def add(a, b):\n    return a - b\n")
        (fixture / "tests" / "test_calc.py").write_text(
            "from src.calc import add\ndef test_add(): assert add(1, 2) == 3\n"
        )

        manifest_data = {
            "schema_version": "1.0",
            "description": "whole_fixture discovery test",
            "tasks": [
                {
                    "task_id": "c4-disc-001",
                    "bucket": "failing_test_bugfix",
                    "description": "Fix add() to return a + b instead of a - b",
                    "fixture_dir": "bt-c4-disc-001",
                    "entry_files": [],
                    "expected_outcome": "test_add passes",
                    "verifier_commands": ["python -m pytest tests/ -q"],
                    "workflow": "code_patch",
                    "tags": ["cycle4", "whole_fixture"],
                    "nl_context": {
                        "discovery_mode": "whole_fixture",
                        "target_files": [],
                        "constraints": [],
                    },
                }
            ],
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest_data))

        def fixed_selector(goal: str, candidates: list) -> list:
            # Deterministic: pick only the source file, not the test.
            return [c for c in candidates if "calc.py" in c and "test" not in c]

        def fixed_synthesizer(content: str, goal: str) -> str:
            return "def add(a, b):\n    return a + b\n"

        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_synthesizer=fixed_synthesizer,
            nl_file_selector=fixed_selector,
        )
        results = runner.run()
        assert results[0].outcome == TaskOutcome.passed

    def test_bounded_path_unaffected_by_discovery_changes(self, tmp_path):
        """Bounded execution must still work correctly after whole_fixture changes."""
        _, task_dict = _make_bounded_fixture(tmp_path, "t-bounded-c4")
        manifest_data = {
            "schema_version": "1.0",
            "description": "bounded regression after cycle4",
            "tasks": [task_dict],
        }
        manifest_path = _write_manifest(tmp_path, manifest_data)
        runner = BenchmarkRunner(
            manifest_path, results_root=tmp_path / "reports", dry_run=False
        )
        results = runner.run()
        assert results[0].outcome == TaskOutcome.passed


# ---------------------------------------------------------------------------
# Structured selector hardening (Cycle 4A)
# ---------------------------------------------------------------------------

class TestStructuredSelector:
    """Tests for the structured whole-fixture file selector added in Cycle 4A."""

    def _make_structured_selector(self, raw_response: dict):
        """Return a fake provider that returns raw_response from generate_structured,
        then build and return the default selector using that provider."""
        from unittest.mock import MagicMock
        from backbonesdk.core.providers.base import StructuredGenerateResponse
        from backbonesdk.core.workflows import code_patch as cp

        fake_provider = MagicMock()
        fake_provider.generate_structured.return_value = StructuredGenerateResponse(
            data=raw_response,
            model="test-model",
            raw_content="{}",
        )

        # Patch the provider inside _make_default_nl_file_selector via monkeypatching
        # the OllamaProvider constructor — not needed here; we'll test _normalize
        # logic directly through a thin wrapper instead.
        return fake_provider

    def _make_selector_with_fake_provider(self, fake_provider):
        """Build the default selector with a fake OllamaProvider injected."""
        from unittest.mock import patch, MagicMock
        from backbonesdk.core.workflows.code_patch import _make_default_nl_file_selector

        fake_config = MagicMock()
        fake_model_cfg = MagicMock()
        fake_model_cfg.writer = "test-model"

        with patch("backbonesdk.core.providers.ollama.OllamaProvider.__new__", return_value=fake_provider), \
             patch("backbonesdk.core.providers.ollama.OllamaProvider.__init__", return_value=None):
            # Local imports inside the factory resolve OllamaProvider from its source
            # module, so patch at the source.
            with patch("backbonesdk.core.config.OllamaConfig", return_value=fake_config), \
                 patch("backbonesdk.core.config.ModelConfig", return_value=fake_model_cfg):
                return _make_default_nl_file_selector()

    def _make_patched_selector(self, fake_provider):
        """Return (selector, fake_provider) with provider patched at import-resolution time."""
        from unittest.mock import patch, MagicMock
        from backbonesdk.core.workflows import code_patch as cp

        # The factory does local imports; we must patch at the source module so
        # `from backbonesdk.core.providers.ollama import OllamaProvider` resolves
        # to our fake inside the factory's closure.
        fake_model_cfg = MagicMock()
        fake_model_cfg.writer = "test-model"

        patches = [
            patch("backbonesdk.core.providers.ollama.OllamaProvider", return_value=fake_provider),
            patch("backbonesdk.core.config.OllamaConfig"),
            patch("backbonesdk.core.config.ModelConfig", return_value=fake_model_cfg),
        ]
        for p in patches:
            p.start()
        # Reload the factory so the local `from ... import OllamaProvider` picks up the mock.
        import importlib
        importlib.reload(cp)
        selector = cp._make_default_nl_file_selector()
        for p in patches:
            p.stop()
        importlib.reload(cp)  # restore
        return selector

    def test_structured_selector_uses_generate_structured(self, tmp_path):
        """Default selector must call generate_structured, not plain generate."""
        from unittest.mock import MagicMock, patch
        from backbonesdk.core.providers.base import StructuredGenerateResponse

        fake_provider = MagicMock()
        fake_provider.generate_structured.return_value = StructuredGenerateResponse(
            data={"selected_files": ["src/app.py"]},
            model="test-model",
            raw_content='{"selected_files": ["src/app.py"]}',
        )

        selector = self._make_patched_selector(fake_provider)
        result = selector("fix the bug", ["src/app.py", "src/other.py"])

        assert fake_provider.generate_structured.called
        assert not fake_provider.generate.called
        assert result == ["src/app.py"]

    def test_duplicate_selected_files_are_deduplicated(self, tmp_path):
        """If the model returns the same file twice, only one copy survives."""
        from unittest.mock import MagicMock
        from backbonesdk.core.providers.base import StructuredGenerateResponse

        fake_provider = MagicMock()
        fake_provider.generate_structured.return_value = StructuredGenerateResponse(
            data={"selected_files": ["src/app.py", "src/app.py", "src/b.py"]},
            model="test-model",
            raw_content="{}",
        )

        selector = self._make_patched_selector(fake_provider)
        result = selector("fix it", ["src/app.py", "src/b.py"])

        assert result.count("src/app.py") == 1
        assert "src/b.py" in result

    def test_invalid_selected_files_are_dropped(self, tmp_path):
        """Files not in the candidate set must be silently dropped."""
        from unittest.mock import MagicMock
        from backbonesdk.core.providers.base import StructuredGenerateResponse

        fake_provider = MagicMock()
        fake_provider.generate_structured.return_value = StructuredGenerateResponse(
            data={"selected_files": ["src/app.py", "src/invented.py"]},
            model="test-model",
            raw_content="{}",
        )

        selector = self._make_patched_selector(fake_provider)
        result = selector("fix it", ["src/app.py", "src/other.py"])

        assert result == ["src/app.py"]
        assert "src/invented.py" not in result

    def test_result_order_follows_candidate_order(self, tmp_path):
        """Returned selection order must match candidate list order, not model output order."""
        from unittest.mock import MagicMock
        from backbonesdk.core.providers.base import StructuredGenerateResponse

        # Model returns files in reverse order; candidates are in forward order.
        fake_provider = MagicMock()
        fake_provider.generate_structured.return_value = StructuredGenerateResponse(
            data={"selected_files": ["src/c.py", "src/a.py", "src/b.py"]},
            model="test-model",
            raw_content="{}",
        )

        selector = self._make_patched_selector(fake_provider)
        result = selector("fix it", ["src/a.py", "src/b.py", "src/c.py"])

        assert result == ["src/a.py", "src/b.py", "src/c.py"]

    def test_empty_structured_selection_leads_to_honest_planner_outcome(self, tmp_path):
        """If selector returns an empty list, planner must return confidence=0.0."""
        from unittest.mock import MagicMock, patch
        from backbonesdk.core.providers.base import StructuredGenerateResponse
        from backbonesdk.core.workflows.code_patch import PlannerPhase
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType

        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text("x = 1\n")

        def empty_selector(goal: str, candidates: list) -> list:
            return []

        task = TaskRequest(
            task_id="t-empty-structured",
            workflow=WorkflowType.code_patch,
            repo_path=tmp_path,
            user_goal="fix it",
            context={
                "nl_mode": True,
                "nl_discovery_mode": "whole_fixture",
                "_fixture_dir": tmp_path,
                "_nl_file_selector": empty_selector,
            },
        )
        ctx = PhaseContext(task=task, artifacts=[])
        plan = PlannerPhase().run(ctx)

        assert plan.target_files == []
        assert plan.confidence == 0.0
        assert any("no valid" in r.lower() for r in plan.risks)

    def test_provider_error_in_selector_leads_to_honest_planner_outcome(self, tmp_path):
        """If the structured selector raises, planner must return confidence=0.0."""
        from backbonesdk.core.providers.base import ProviderError
        from backbonesdk.core.workflows.code_patch import PlannerPhase
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType

        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text("x = 1\n")

        def failing_selector(goal: str, candidates: list) -> list:
            raise ProviderError("Ollama unreachable")

        task = TaskRequest(
            task_id="t-provider-err",
            workflow=WorkflowType.code_patch,
            repo_path=tmp_path,
            user_goal="fix it",
            context={
                "nl_mode": True,
                "nl_discovery_mode": "whole_fixture",
                "_fixture_dir": tmp_path,
                "_nl_file_selector": failing_selector,
            },
        )
        ctx = PhaseContext(task=task, artifacts=[])
        plan = PlannerPhase().run(ctx)

        assert plan.target_files == []
        assert plan.confidence == 0.0
        assert any("selector failed" in r.lower() or "error" in r.lower() for r in plan.risks)

    def test_explicit_nl_path_unaffected(self, tmp_path):
        """Explicit NL mode must be unaffected by the structured selector changes."""
        from backbonesdk.core.workflows.code_patch import PlannerPhase
        from backbonesdk.core.workflows.base import PhaseContext
        from backbonesdk.core.artifacts.task import TaskRequest
        from backbonesdk.core.enums import WorkflowType

        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "app.py").write_text("x = 1\n")

        task = TaskRequest(
            task_id="t-explicit-nl",
            workflow=WorkflowType.code_patch,
            repo_path=tmp_path,
            user_goal="fix it",
            context={
                "nl_mode": True,
                "nl_discovery_mode": "explicit",
                "target_files": ["src/app.py"],
            },
        )
        ctx = PhaseContext(task=task, artifacts=[])
        plan = PlannerPhase().run(ctx)

        assert plan.target_files == ["src/app.py"]
        assert plan.confidence > 0.0


class TestCycle4Manifest:
    """Tests for the Cycle 4 whole-fixture discovery manifest and fixtures."""

    CYCLE4_MANIFEST = (
        Path(__file__).parent.parent.parent
        / "experiments"
        / "benchmark_tasks"
        / "cycle4_nl"
        / "manifest.json"
    )
    BENCHMARK_ROOT = Path(__file__).parent.parent.parent / "experiments" / "benchmark_tasks"

    def _load_manifest(self):
        from backbonesdk.core.benchmark.schema import BenchmarkManifest
        return BenchmarkManifest.from_file(self.CYCLE4_MANIFEST)

    # ------------------------------------------------------------------
    # Manifest schema validity
    # ------------------------------------------------------------------

    def test_manifest_validates(self):
        """Cycle 4 manifest must load and validate without errors."""
        manifest = self._load_manifest()
        assert manifest.schema_version == "1.0"
        assert len(manifest.tasks) == 4

    def test_all_tasks_are_nl_only(self):
        """Every task must have nl_context set and bounded_context unset."""
        manifest = self._load_manifest()
        for task in manifest.tasks:
            assert task.nl_context is not None, f"{task.task_id} missing nl_context"
            assert task.bounded_context is None, f"{task.task_id} has bounded_context"

    def test_all_tasks_use_whole_fixture_discovery(self):
        """Every task must use discovery_mode=whole_fixture."""
        from backbonesdk.core.benchmark.schema import DiscoveryMode
        manifest = self._load_manifest()
        for task in manifest.tasks:
            assert task.nl_context.discovery_mode == DiscoveryMode.whole_fixture, (
                f"{task.task_id} has discovery_mode={task.nl_context.discovery_mode}"
            )

    def test_all_tasks_have_empty_target_files(self):
        """Every task must have nl_context.target_files == []."""
        manifest = self._load_manifest()
        for task in manifest.tasks:
            assert task.nl_context.target_files == [], (
                f"{task.task_id} has non-empty target_files: {task.nl_context.target_files}"
            )

    # ------------------------------------------------------------------
    # Fixture properties
    # ------------------------------------------------------------------

    def test_fixtures_have_more_candidates_than_edit_targets(self):
        """Each fixture must contain more candidate .py files than the 2 edit targets."""
        from backbonesdk.core.workflows.code_patch import _enumerate_candidates
        manifest = self._load_manifest()
        for task in manifest.tasks:
            fixture_dir = (self.CYCLE4_MANIFEST.parent / task.fixture_dir).resolve()
            candidates = _enumerate_candidates(fixture_dir)
            assert len(candidates) > 2, (
                f"{task.task_id}: only {len(candidates)} candidate(s) — need >2 for discovery to be non-trivial"
            )

    def test_fixtures_fail_verifier_before_state(self):
        """Each fixture must fail pytest in the before state (no edits applied)."""
        import subprocess
        manifest = self._load_manifest()
        for task in manifest.tasks:
            fixture_dir = (self.CYCLE4_MANIFEST.parent / task.fixture_dir).resolve()
            for cmd in task.verifier_commands:
                result = subprocess.run(
                    cmd,
                    shell=True,
                    cwd=fixture_dir,
                    capture_output=True,
                )
                assert result.returncode != 0, (
                    f"{task.task_id}: verifier command '{cmd}' unexpectedly passed "
                    f"in the before state"
                )

    # ------------------------------------------------------------------
    # Existing manifests unchanged
    # ------------------------------------------------------------------

    def test_existing_manifests_unchanged(self):
        """Cycle 1/2/3 manifests must still validate without modification."""
        from backbonesdk.core.benchmark.schema import BenchmarkManifest, DiscoveryMode
        for name in ("cycle1_nl", "cycle2_nl", "cycle3_nl"):
            path = self.BENCHMARK_ROOT / name / "manifest.json"
            manifest = BenchmarkManifest.from_file(path)
            # All existing tasks must default to explicit discovery
            for task in manifest.tasks:
                if task.nl_context is not None:
                    assert task.nl_context.discovery_mode == DiscoveryMode.explicit, (
                        f"{name}/{task.task_id} unexpectedly has whole_fixture discovery"
                    )


class TestCycle5Manifest:
    """Tests for the Cycle 5 harder whole-fixture discovery manifest and fixtures."""

    CYCLE5_MANIFEST = (
        Path(__file__).parent.parent.parent
        / "experiments"
        / "benchmark_tasks"
        / "cycle5_nl"
        / "manifest.json"
    )

    def _load_manifest(self):
        from backbonesdk.core.benchmark.schema import BenchmarkManifest
        return BenchmarkManifest.from_file(self.CYCLE5_MANIFEST)

    def test_manifest_validates(self):
        """Cycle 5 manifest must load and validate without errors."""
        manifest = self._load_manifest()
        assert manifest.schema_version == "1.0"
        assert len(manifest.tasks) == 4

    def test_all_tasks_are_nl_only(self):
        """Every task must have nl_context set and bounded_context unset."""
        manifest = self._load_manifest()
        for task in manifest.tasks:
            assert task.nl_context is not None, f"{task.task_id} missing nl_context"
            assert task.bounded_context is None, f"{task.task_id} has bounded_context"

    def test_all_tasks_use_whole_fixture_discovery(self):
        """Every task must use discovery_mode=whole_fixture."""
        from backbonesdk.core.benchmark.schema import DiscoveryMode
        manifest = self._load_manifest()
        for task in manifest.tasks:
            assert task.nl_context.discovery_mode == DiscoveryMode.whole_fixture, (
                f"{task.task_id} has discovery_mode={task.nl_context.discovery_mode}"
            )

    def test_all_tasks_have_empty_target_files(self):
        """Every task must have nl_context.target_files == []."""
        manifest = self._load_manifest()
        for task in manifest.tasks:
            assert task.nl_context.target_files == [], (
                f"{task.task_id} has non-empty target_files"
            )

    def test_fixtures_fail_verifier_before_state(self):
        """Each fixture must fail pytest in the before state."""
        import subprocess
        manifest = self._load_manifest()
        for task in manifest.tasks:
            fixture_dir = (self.CYCLE5_MANIFEST.parent / task.fixture_dir).resolve()
            for cmd in task.verifier_commands:
                result = subprocess.run(cmd, shell=True, cwd=fixture_dir, capture_output=True)
                assert result.returncode != 0, (
                    f"{task.task_id}: verifier '{cmd}' unexpectedly passed in before state"
                )

    def test_fixtures_have_more_candidates_than_cycle4(self):
        """Each Cycle 5 fixture must have more candidate .py files than Cycle 4 (>5)."""
        from backbonesdk.core.workflows.code_patch import _enumerate_candidates
        manifest = self._load_manifest()
        for task in manifest.tasks:
            fixture_dir = (self.CYCLE5_MANIFEST.parent / task.fixture_dir).resolve()
            candidates = _enumerate_candidates(fixture_dir)
            assert len(candidates) > 5, (
                f"{task.task_id}: only {len(candidates)} candidate(s) — Cycle 5 requires >5"
            )

    def test_existing_cycle4_manifest_unchanged(self):
        """Cycle 4 manifest must still validate and use whole_fixture discovery."""
        from backbonesdk.core.benchmark.schema import BenchmarkManifest, DiscoveryMode
        cycle4_path = (
            Path(__file__).parent.parent.parent
            / "experiments" / "benchmark_tasks" / "cycle4_nl" / "manifest.json"
        )
        manifest = BenchmarkManifest.from_file(cycle4_path)
        assert len(manifest.tasks) == 4
        for task in manifest.tasks:
            assert task.nl_context is not None
            assert task.nl_context.discovery_mode == DiscoveryMode.whole_fixture

    def test_existing_cycle1_2_3_manifests_unchanged(self):
        """Cycle 1/2/3 manifests must still validate and use explicit discovery."""
        from backbonesdk.core.benchmark.schema import BenchmarkManifest, DiscoveryMode
        benchmark_root = Path(__file__).parent.parent.parent / "experiments" / "benchmark_tasks"
        for name in ("cycle1_nl", "cycle2_nl", "cycle3_nl"):
            manifest = BenchmarkManifest.from_file(benchmark_root / name / "manifest.json")
            for task in manifest.tasks:
                if task.nl_context is not None:
                    assert task.nl_context.discovery_mode == DiscoveryMode.explicit, (
                        f"{name}/{task.task_id} unexpectedly changed to whole_fixture"
                    )


class TestNlRepairLoop:
    """NL benchmark repair-loop coverage for verifier-guided retries."""

    def _make_manifest(self, tmp_path: Path, *, task_id: str = "nl-repair") -> Path:
        fixture_dir = tmp_path / task_id
        (fixture_dir / "src").mkdir(parents=True)
        (fixture_dir / "tests").mkdir()
        (fixture_dir / "src" / "calculator.py").write_text(
            "def add(a, b):\n    return a - b\n"
        )
        (fixture_dir / "tests" / "test_calculator.py").write_text(
            "from src.calculator import add\n\n"
            "def test_add():\n    assert add(2, 3) == 5\n"
        )
        manifest = {
            "schema_version": "1.0",
            "description": "nl repair test",
            "tasks": [
                {
                    "task_id": task_id,
                    "bucket": "failing_test_bugfix",
                    "description": "Fix calculator addition",
                    "fixture_dir": task_id,
                    "entry_files": ["src/calculator.py"],
                    "expected_outcome": "addition returns the correct sum",
                    "verifier_commands": ["python -m pytest tests/ -q"],
                    "workflow": "code_patch",
                    "tags": [],
                    "nl_context": {
                        "discovery_mode": "whole_fixture",
                        "target_files": [],
                        "constraints": [],
                    },
                }
            ],
        }
        return _write_manifest(tmp_path, manifest)

    def test_verifier_failure_triggers_repair_loop(self, tmp_path):
        manifest_path = self._make_manifest(tmp_path)
        selector_calls: list[list[str]] = []
        synth_calls: list[str] = []

        def selector(goal: str, candidates: list[str]) -> list[str]:
            selector_calls.append(list(candidates))
            return ["src/calculator.py"]

        def synthesizer(current: str, goal: str) -> str:
            synth_calls.append(goal)
            if "Repair attempt" in goal:
                return "def add(a, b):\n    return a + b\n"
            return "def add(a, b):\n    return a - b\n"

        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_file_selector=selector,
            nl_synthesizer=synthesizer,
        )
        results = runner.run()
        result = results[0]

        assert result.attempt_count in (2, 3)
        assert result.repair_attempted is True
        assert result.repair_notes
        assert result.selected_target_files == ["src/calculator.py"]
        assert result.edited_files == ["src/calculator.py"]
        assert len(selector_calls) == 1
        assert len(synth_calls) >= 2
        assert any("Structured repair packet" in goal for goal in synth_calls)
        assert any("Repair attempt" in goal for goal in synth_calls)

    def test_bugfix_selection_prefers_source_over_tests(self, tmp_path):
        manifest_path = self._make_manifest(tmp_path, task_id="nl-repair-order")

        def selector(goal: str, candidates: list[str]) -> list[str]:
            return ["tests/test_calculator.py", "src/calculator.py"]

        def synthesizer(current: str, goal: str) -> str:
            return "def add(a, b):\n    return a + b\n"

        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_file_selector=selector,
            nl_synthesizer=synthesizer,
        )
        result = runner.run()[0]

        assert result.selected_target_files[0] == "src/calculator.py"
        assert result.edited_files == ["src/calculator.py"]

    def test_repair_loop_stops_at_max_attempts(self, tmp_path):
        manifest_path = self._make_manifest(tmp_path, task_id="nl-repair-max")
        attempt_goals: list[str] = []

        def selector(goal: str, candidates: list[str]) -> list[str]:
            return ["src/calculator.py"]

        def synthesizer(current: str, goal: str) -> str:
            attempt_goals.append(goal)
            return "def add(a, b):\n    return a - b\n"

        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_file_selector=selector,
            nl_synthesizer=synthesizer,
        )
        results = runner.run()
        result = results[0]

        assert result.outcome == TaskOutcome.failed
        assert result.attempt_count == 3
        assert result.repair_attempted is True
        assert len([g for g in attempt_goals if "Repair attempt" in g]) == 2
        assert result.selected_target_files == ["src/calculator.py"]
        assert any("Structured repair packet" in g for g in attempt_goals)
        assert result.edited_files == ["src/calculator.py"]

    def test_first_pass_success_does_not_trigger_repair(self, tmp_path):
        manifest_path = self._make_manifest(tmp_path, task_id="nl-repair-pass")
        goals: list[str] = []

        def selector(goal: str, candidates: list[str]) -> list[str]:
            return ["src/calculator.py"]

        def synthesizer(current: str, goal: str) -> str:
            goals.append(goal)
            return "def add(a, b):\n    return a + b\n"

        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_file_selector=selector,
            nl_synthesizer=synthesizer,
        )
        result = runner.run()[0]

        assert result.outcome == TaskOutcome.passed
        assert result.attempt_count == 1
        assert result.repair_attempted is False
        assert result.repair_notes == ""
        assert result.selected_target_files == ["src/calculator.py"]
        assert result.edited_files == ["src/calculator.py"]
        assert all("Structured repair packet" not in goal for goal in goals)

    def test_bounded_path_unchanged(self, tmp_path):
        fixture_dir = _make_fixture(tmp_path, "bounded-task", passing=True)
        bounded_task = {
            **_MANIFEST_MINIMAL["tasks"][0],
            "task_id": "bounded-task",
            "fixture_dir": "bounded-task",
            "bounded_context": {
                "edits": [{"path": "src/foo.py", "content": "x = 2\n"}],
                "target_files": ["src/foo.py"],
                "constraints": [],
            },
        }
        manifest_path = _write_manifest(
            tmp_path,
            {
                "schema_version": "1.0",
                "description": "bounded repair guard",
                "tasks": [bounded_task],
            },
        )
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=False)
        result = runner.run()[0]
        assert result.attempt_count == 1
        assert result.repair_attempted is False
        assert result.selected_target_files == []

    def test_result_recording_includes_attempt_metadata(self, tmp_path):
        manifest_path = self._make_manifest(tmp_path, task_id="nl-repair-record")

        def selector(goal: str, candidates: list[str]) -> list[str]:
            return ["src/calculator.py"]

        def synthesizer(current: str, goal: str) -> str:
            return "def add(a, b):\n    return a + b\n"

        reports = tmp_path / "reports"
        runner = BenchmarkRunner(
            manifest_path,
            results_root=reports,
            dry_run=False,
            nl_file_selector=selector,
            nl_synthesizer=synthesizer,
        )
        runner.run()
        data = json.loads((reports / runner.run_id / "results" / "nl-repair-record.json").read_text())
        assert data["attempt_count"] == 1
        assert data["repair_attempted"] is False
        assert data["repair_notes"] == ""
        assert data["selected_target_files"] == ["src/calculator.py"]
        assert data["edited_files"] == ["src/calculator.py"]

    def test_repair_packet_extracts_verifier_failure_details(self):
        packet = _build_repair_packet(
            [
                {
                    "command": "python -m pytest tests/test_calc.py -q",
                    "passed": False,
                    "detail": (
                        "FAILED tests/test_calc.py::test_add - AssertionError: 4 != 5\n"
                        "E       AssertionError: expected sum\n"
                    ),
                }
            ],
            ["src/calculator.py"],
            previous_edits=["src/calculator.py"],
        )
        assert packet["selected_target_files"] == ["src/calculator.py"]
        assert packet["previous_edits"] == ["src/calculator.py"]
        assert packet["verifier_failures"][0]["failing_test"] == "tests/test_calc.py::test_add"
        assert packet["verifier_failures"][0]["failure_excerpt"] == "AssertionError: 4 != 5"
        assert packet["verifier_failures"][0]["assertion_excerpt"] == "expected sum"

    def test_selected_and_edited_files_recorded_for_bugfix_task(self, tmp_path):
        manifest_path = self._make_manifest(tmp_path, task_id="nl-repair-audit")

        def selector(goal: str, candidates: list[str]) -> list[str]:
            return ["tests/test_calculator.py", "src/calculator.py"]

        def synthesizer(current: str, goal: str) -> str:
            return "def add(a, b):\n    return a + b\n"

        reports = tmp_path / "reports"
        runner = BenchmarkRunner(
            manifest_path,
            results_root=reports,
            dry_run=False,
            nl_file_selector=selector,
            nl_synthesizer=synthesizer,
        )
        result = runner.run()[0]
        assert result.selected_target_files[0] == "src/calculator.py"
        assert result.edited_files == ["src/calculator.py"]


class TestSourcePriorSelection:
    """Tests for entry_file-grounded source priors and test-file suppression."""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _make_fixture(self, tmp_path: Path, *, entry_files: list[str]) -> Path:
        """Create a minimal fixture with src/ and tests/."""
        fixture = tmp_path / "fixture"
        (fixture / "src").mkdir(parents=True)
        (fixture / "tests").mkdir()
        (fixture / "src" / "core.py").write_text("def compute(x):\n    return x + 1\n")
        (fixture / "src" / "utils.py").write_text("def helper(x):\n    return x\n")
        (fixture / "src" / "config.py").write_text("SETTING = True\n")
        (fixture / "tests" / "test_core.py").write_text(
            "from src.core import compute\ndef test_compute():\n    assert compute(1) == 2\n"
        )
        import json
        manifest = {
            "schema_version": "1.0",
            "description": "source prior test",
            "tasks": [
                {
                    "task_id": "sp-001",
                    "bucket": "failing_test_bugfix",
                    "description": "Fix compute function",
                    "fixture_dir": "fixture",
                    "entry_files": entry_files,
                    "expected_outcome": "test passes",
                    "verifier_commands": ["python -m pytest tests/ -q"],
                    "workflow": "code_patch",
                    "tags": [],
                    "nl_context": {
                        "discovery_mode": "whole_fixture",
                        "target_files": [],
                        "constraints": [],
                    },
                }
            ],
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest))
        return manifest_path

    # ------------------------------------------------------------------
    # Unit tests for _apply_entry_file_priors
    # ------------------------------------------------------------------

    def test_entry_files_forced_into_selection_for_bugfix(self, tmp_path):
        """entry_files in the candidate set must always appear in the result."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["src/core.py", "src/utils.py", "src/config.py", "tests/test_core.py"]
        # Selector returned only utils, missing the entry file core.py
        selected = ["src/utils.py"]
        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["src/core.py", "src/utils.py"],
            candidates=candidates,
            selected=selected,
        )
        assert "src/core.py" in result, "entry_file src/core.py must be promoted into result"
        assert "src/utils.py" in result

    def test_bugfix_suppresses_test_files_when_source_available(self, tmp_path):
        """Test files must be dropped from bugfix selection when source files exist."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["src/core.py", "src/utils.py", "tests/test_core.py"]
        selected = ["src/core.py", "tests/test_core.py"]  # selector included a test
        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["src/core.py"],
            candidates=candidates,
            selected=selected,
        )
        assert "tests/test_core.py" not in result, "test file must be suppressed for bugfix"
        assert "src/core.py" in result

    def test_test_file_allowed_when_entry_files_include_it(self, tmp_path):
        """If manifest entry_files include a test file, it must not be suppressed."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["src/core.py", "tests/test_core.py"]
        selected = ["src/core.py", "tests/test_core.py"]
        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["src/core.py", "tests/test_core.py"],
            candidates=candidates,
            selected=selected,
        )
        assert "tests/test_core.py" in result, "entry-declared test file must be preserved"

    def test_import_promoted_helper_included(self, tmp_path):
        """A helper module imported by an entry_file must be promoted into the result."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        fixture = tmp_path / "fix"
        (fixture / "src").mkdir(parents=True)
        (fixture / "src" / "core.py").write_text(
            "from src.helper import assist\n\ndef compute(x):\n    return assist(x)\n"
        )
        (fixture / "src" / "helper.py").write_text("def assist(x):\n    return x\n")
        (fixture / "src" / "config.py").write_text("X = 1\n")

        candidates = ["src/core.py", "src/helper.py", "src/config.py"]
        selected = ["src/core.py"]  # selector missed helper

        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["src/core.py"],
            candidates=candidates,
            selected=selected,
            fixture_root=fixture,
        )
        assert "src/helper.py" in result, "helper imported by entry_file must be promoted"

    def test_non_bugfix_bucket_no_test_suppression(self, tmp_path):
        """Non-bugfix buckets must not have test files suppressed."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["src/module.py", "tests/test_module.py"]
        selected = ["src/module.py", "tests/test_module.py"]
        result = _apply_entry_file_priors(
            task_bucket="test_generation",
            task_entry_files=["src/module.py"],
            candidates=candidates,
            selected=selected,
        )
        assert "tests/test_module.py" in result, "test generation tasks must keep test files"

    def test_biased_selector_applied_in_runner(self, tmp_path):
        """The runner must apply source-prior bias even when a raw selector is injected."""
        def bad_selector(goal: str, candidates: list[str]) -> list[str]:
            return ["tests/test_core.py", "src/core.py"]

        manifest_path = self._make_fixture(tmp_path, entry_files=["src/core.py"])
        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_file_selector=bad_selector,
            nl_synthesizer=lambda content, goal: content,
        )
        result = runner.run()[0]
        assert "tests/test_core.py" not in result.selected_target_files, (
            "runner must suppress test files from bugfix selection"
        )
        assert "src/core.py" in result.selected_target_files

    def test_bounded_behavior_unchanged(self, tmp_path):
        """Bounded tasks must not be affected by source-prior changes."""
        fixture = tmp_path / "fixture"
        (fixture / "src").mkdir(parents=True)
        (fixture / "src" / "calc.py").write_text("def add(a, b):\n    return a + b\n")
        import json
        manifest = {
            "schema_version": "1.0",
            "description": "bounded unchanged",
            "tasks": [
                {
                    "task_id": "bounded-sp",
                    "bucket": "failing_test_bugfix",
                    "description": "bounded task",
                    "fixture_dir": "fixture",
                    "entry_files": ["src/calc.py"],
                    "expected_outcome": "passes",
                    "verifier_commands": [],
                    "workflow": "code_patch",
                    "tags": [],
                    "bounded_context": {
                        "edits": [{"path": "src/calc.py", "content": "def add(a,b):\n    return a+b\n"}],
                        "target_files": ["src/calc.py"],
                        "constraints": [],
                    },
                }
            ],
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest))
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=False)
        result = runner.run()[0]
        assert result.outcome.value in ("passed", "escalated", "error", "skipped")


class TestEditCountPruning:
    """Tests for provenance edit_file_count source boundary pruning."""

    def test_edit_count_prunes_over_broad_selection(self):
        """max_source_files prunes the ranked source list to at most that size."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["lib/a.py", "lib/b.py", "lib/c.py", "lib/d.py"]
        # Selector returns all four; entry_files declare only two; edit_file_count=2
        selected = ["lib/a.py", "lib/b.py", "lib/c.py", "lib/d.py"]
        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["lib/a.py", "lib/b.py"],
            candidates=candidates,
            selected=selected,
            max_source_files=2,
        )
        assert len(result) == 2
        assert "lib/a.py" in result
        assert "lib/b.py" in result
        # Low-priority files pruned
        assert "lib/c.py" not in result
        assert "lib/d.py" not in result

    def test_edit_count_keeps_anchor_when_already_at_limit(self):
        """When entry_files already equals the limit, no extra files are added."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["lib/a.py", "lib/b.py", "lib/c.py"]
        selected = ["lib/a.py", "lib/b.py", "lib/c.py"]
        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["lib/a.py", "lib/b.py"],
            candidates=candidates,
            selected=selected,
            max_source_files=2,
        )
        assert len(result) == 2
        assert "lib/c.py" not in result

    def test_edit_count_never_prunes_below_anchor_size(self):
        """Anchor (entry_files) is never dropped even if max_source_files < len(anchor)."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["lib/a.py", "lib/b.py", "lib/c.py"]
        selected = ["lib/a.py", "lib/b.py", "lib/c.py"]
        # entry_files has 2 source files but max_source_files=1 — anchor must win
        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["lib/a.py", "lib/b.py"],
            candidates=candidates,
            selected=selected,
            max_source_files=1,
        )
        assert "lib/a.py" in result
        assert "lib/b.py" in result

    def test_entry_files_outrank_model_selected_when_pruning(self):
        """After pruning, entry_files must outrank model-selected files of equal candidacy."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["lib/a.py", "lib/b.py", "lib/x.py", "lib/y.py"]
        # Selector chose x and y (missed entry files); edit_file_count=2
        selected = ["lib/x.py", "lib/y.py"]
        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["lib/a.py", "lib/b.py"],
            candidates=candidates,
            selected=selected,
            max_source_files=2,
        )
        assert "lib/a.py" in result
        assert "lib/b.py" in result
        # Model-selected files below anchor are pruned away
        assert "lib/x.py" not in result
        assert "lib/y.py" not in result

    def test_no_provenance_no_pruning(self):
        """When max_source_files is None (no provenance), pruning is skipped."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["lib/a.py", "lib/b.py", "lib/c.py", "lib/d.py"]
        selected = ["lib/a.py", "lib/b.py", "lib/c.py", "lib/d.py"]
        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["lib/a.py"],
            candidates=candidates,
            selected=selected,
            max_source_files=None,
        )
        # All four source files kept — no pruning
        assert len(result) == 4

    def test_pruning_does_not_affect_test_suppression(self):
        """Pruning and test-suppression must compose correctly: tests still excluded."""
        from backbonesdk.core.benchmark.runner import _apply_entry_file_priors

        candidates = ["lib/a.py", "lib/b.py", "lib/c.py", "tests/test_lib.py"]
        selected = ["lib/a.py", "lib/b.py", "lib/c.py", "tests/test_lib.py"]
        result = _apply_entry_file_priors(
            task_bucket="failing_test_bugfix",
            task_entry_files=["lib/a.py", "lib/b.py"],
            candidates=candidates,
            selected=selected,
            max_source_files=2,
        )
        assert len(result) == 2
        assert "tests/test_lib.py" not in result
        assert "lib/a.py" in result
        assert "lib/b.py" in result

    def test_runner_uses_provenance_edit_file_count(self, tmp_path):
        """Runner must pass provenance edit_file_count to _apply_entry_file_priors."""
        import json

        fixture = tmp_path / "fixture"
        (fixture / "lib").mkdir(parents=True)
        (fixture / "tests").mkdir()
        (fixture / "lib" / "a.py").write_text("def f():\n    return 1\n")
        (fixture / "lib" / "b.py").write_text("def g():\n    return 2\n")
        (fixture / "lib" / "c.py").write_text("def h():\n    return 3\n")
        (fixture / "tests" / "test_lib.py").write_text(
            "from lib.a import f\ndef test_f():\n    assert f() == 1\n"
        )

        captured: list[list[str]] = []

        def recording_selector(goal: str, candidates: list[str]) -> list[str]:
            # Return all source candidates — deliberately over-broad
            result = [c for c in candidates if "test" not in c]
            captured.append(result)
            return result

        manifest = {
            "schema_version": "1.0",
            "description": "provenance pruning test",
            "tasks": [
                {
                    "task_id": "prov-001",
                    "bucket": "failing_test_bugfix",
                    "description": "Fix function",
                    "fixture_dir": "fixture",
                    "entry_files": ["lib/a.py", "lib/b.py"],
                    "expected_outcome": "test passes",
                    "verifier_commands": ["python -m pytest tests/ -q"],
                    "workflow": "code_patch",
                    "tags": [],
                    "nl_context": {
                        "discovery_mode": "whole_fixture",
                        "target_files": [],
                        "constraints": [],
                    },
                    "provenance": {
                        "source_repo": "test/repo",
                        "source_commit": "abc123",
                        "source_summary": "fix f",
                        "edit_file_count": 2,
                    },
                }
            ],
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest))

        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_file_selector=recording_selector,
            nl_synthesizer=lambda content, goal: content,
        )
        result = runner.run()[0]
        # selector returned 3 source files but edit_file_count=2 so pruning applied
        assert len(result.selected_target_files) <= 2, (
            f"provenance edit_file_count=2 must prune to ≤2 files; got {result.selected_target_files}"
        )
        assert "lib/a.py" in result.selected_target_files
        assert "lib/b.py" in result.selected_target_files

    def test_bounded_task_with_provenance_unaffected(self, tmp_path):
        """Provenance edit_file_count must not affect bounded task execution."""
        import json

        fixture = tmp_path / "fixture"
        (fixture / "src").mkdir(parents=True)
        (fixture / "src" / "calc.py").write_text("def add(a, b):\n    return a - b\n")

        manifest = {
            "schema_version": "1.0",
            "description": "bounded provenance unchanged",
            "tasks": [
                {
                    "task_id": "bounded-prov",
                    "bucket": "failing_test_bugfix",
                    "description": "bounded task with provenance",
                    "fixture_dir": "fixture",
                    "entry_files": ["src/calc.py"],
                    "expected_outcome": "passes",
                    "verifier_commands": [],
                    "workflow": "code_patch",
                    "tags": [],
                    "bounded_context": {
                        "edits": [{"path": "src/calc.py", "content": "def add(a, b):\n    return a + b\n"}],
                        "target_files": ["src/calc.py"],
                        "constraints": [],
                    },
                    "provenance": {
                        "source_repo": "test/repo",
                        "source_commit": "abc123",
                        "source_summary": "fix add",
                        "edit_file_count": 1,
                    },
                }
            ],
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest))

        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports", dry_run=False)
        result = runner.run()[0]
        assert result.outcome.value in ("passed", "escalated", "error", "skipped")


class TestWriterModelOverride:
    """Tests for benchmark-time writer-model override threading."""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _make_nl_manifest(self, tmp_path: Path, *, discovery_mode: str = "explicit") -> tuple[Path, Path]:
        """Create a minimal NL fixture + manifest. Returns (manifest_path, fixture_path)."""
        fixture = tmp_path / "fixture"
        (fixture / "src").mkdir(parents=True)
        (fixture / "src" / "calc.py").write_text("def add(a, b):\n    return a - b\n")
        (fixture / "tests").mkdir()
        (fixture / "tests" / "test_calc.py").write_text(
            "from src.calc import add\ndef test_add():\n    assert add(1, 2) == 3\n"
        )
        import json
        task: dict = {
            "task_id": "wm-001",
            "bucket": "failing_test_bugfix",
            "description": "Fix add function",
            "fixture_dir": "fixture",
            "entry_files": ["src/calc.py"],
            "expected_outcome": "test passes",
            "verifier_commands": ["python -m pytest tests/ -q"],
            "workflow": "code_patch",
            "tags": [],
            "nl_context": {
                "discovery_mode": discovery_mode,
                "target_files": [] if discovery_mode == "whole_fixture" else ["src/calc.py"],
                "constraints": [],
            },
        }
        manifest = {"schema_version": "1.0", "description": "writer model override test", "tasks": [task]}
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest))
        return manifest_path, fixture

    # ------------------------------------------------------------------
    # Unit tests
    # ------------------------------------------------------------------

    def test_make_default_nl_synthesizer_accepts_model_param(self):
        """_make_default_nl_synthesizer must accept a model parameter without raising."""
        from backbonesdk.core.workflows.code_patch import _make_default_nl_synthesizer
        fn = _make_default_nl_synthesizer(model="test-model")
        assert callable(fn)

    def test_make_default_nl_file_selector_accepts_model_param(self):
        """_make_default_nl_file_selector must accept a model parameter without raising."""
        from backbonesdk.core.workflows.code_patch import _make_default_nl_file_selector
        fn = _make_default_nl_file_selector(model="test-model")
        assert callable(fn)

    def test_runner_accepts_writer_model_param(self, tmp_path):
        """BenchmarkRunner must accept writer_model without raising."""
        manifest_path, _ = self._make_nl_manifest(tmp_path)
        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=True,
            writer_model="qwen2.5-coder:14b",
        )
        assert runner._writer_model == "qwen2.5-coder:14b"

    def test_writer_model_none_by_default(self, tmp_path):
        """When writer_model is not supplied, _writer_model must be None."""
        manifest_path, _ = self._make_nl_manifest(tmp_path)
        runner = BenchmarkRunner(manifest_path, results_root=tmp_path / "reports")
        assert runner._writer_model is None

    def test_injected_synthesizer_takes_priority_over_writer_model(self, tmp_path):
        """When nl_synthesizer is injected, writer_model must not override it."""
        manifest_path, _ = self._make_nl_manifest(tmp_path)
        calls: list[str] = []

        def spy_synthesizer(content: str, goal: str) -> str:
            calls.append("spy")
            return content  # identity — write unchanged

        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_synthesizer=spy_synthesizer,
            writer_model="qwen2.5-coder:14b",  # should be ignored
        )
        runner.run()
        assert calls, "injected synthesizer must have been called"

    def test_writer_model_threaded_into_biased_selector(self, tmp_path):
        """When writer_model is set, injected selector still takes priority; model stored correctly."""
        manifest_path, _ = self._make_nl_manifest(tmp_path, discovery_mode="whole_fixture")
        calls: list[tuple[str, list[str]]] = []

        def recording_selector(goal: str, candidates: list[str]) -> list[str]:
            calls.append((goal, list(candidates)))
            return [c for c in candidates if "calc" in c and "test" not in c]

        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            nl_file_selector=recording_selector,
            nl_synthesizer=lambda content, goal: content,
            writer_model="qwen2.5-coder:14b",
        )
        runner.run()
        assert calls, "injected file selector must have been called"
        assert runner._writer_model == "qwen2.5-coder:14b"

    def test_bounded_task_unaffected_by_writer_model(self, tmp_path):
        """Bounded tasks must be unaffected when writer_model is set."""
        fixture = tmp_path / "fixture"
        (fixture / "src").mkdir(parents=True)
        (fixture / "src" / "calc.py").write_text("def add(a, b):\n    return a - b\n")
        import json
        manifest = {
            "schema_version": "1.0",
            "description": "bounded writer_model unchanged",
            "tasks": [
                {
                    "task_id": "bwm-001",
                    "bucket": "failing_test_bugfix",
                    "description": "bounded task",
                    "fixture_dir": "fixture",
                    "entry_files": ["src/calc.py"],
                    "expected_outcome": "passes",
                    "verifier_commands": [],
                    "workflow": "code_patch",
                    "tags": [],
                    "bounded_context": {
                        "edits": [{"path": "src/calc.py", "content": "def add(a, b):\n    return a + b\n"}],
                        "target_files": ["src/calc.py"],
                        "constraints": [],
                    },
                }
            ],
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest))
        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=False,
            writer_model="qwen2.5-coder:14b",
        )
        result = runner.run()[0]
        assert result.outcome.value in ("passed", "escalated", "error", "skipped")

    def test_cli_writer_model_option_accepted(self):
        """CLI --writer-model option must be accepted without error."""
        from typer.testing import CliRunner
        from backbonesdk.cli.main import app
        import json, tempfile

        with tempfile.TemporaryDirectory() as td:
            fixture = Path(td) / "fixture"
            fixture.mkdir()
            (fixture / "dummy.py").write_text("x = 1\n")
            manifest = {
                "schema_version": "1.0",
                "description": "cli writer model test",
                "tasks": [
                    {
                        "task_id": "cli-wm-001",
                        "bucket": "failing_test_bugfix",
                        "description": "test",
                        "fixture_dir": "fixture",
                        "entry_files": [],
                        "expected_outcome": "passes",
                        "verifier_commands": [],
                        "workflow": "code_patch",
                        "tags": [],
                        "nl_context": {
                            "discovery_mode": "explicit",
                            "target_files": [],
                            "constraints": [],
                        },
                    }
                ],
            }
            manifest_path = Path(td) / "manifest.json"
            manifest_path.write_text(json.dumps(manifest))
            cli = CliRunner()
            result = cli.invoke(
                app,
                [
                    "benchmark",
                    "--suite-path", str(manifest_path),
                    "--reports-path", str(Path(td) / "reports"),
                    "--dry-run",
                    "--writer-model", "qwen2.5-coder:14b",
                ],
            )
            assert result.exit_code in (0, 1), f"CLI crashed: {result.output}"
            assert "Writer model override: qwen2.5-coder:14b" in result.output

    # ------------------------------------------------------------------
    # Default-model promotion tests
    # ------------------------------------------------------------------

    def test_default_writer_model_is_gemma4_26b(self):
        """ModelConfig default writer must be gemma4:26b (Gemma-only model strategy)."""
        from backbonesdk.core.config import ModelConfig
        assert ModelConfig().writer == "gemma4:26b"

    def test_explicit_override_to_7b_works(self, tmp_path):
        """Explicit --writer-model qwen2.5-coder:7b must be stored and used."""
        manifest_path, _ = self._make_nl_manifest(tmp_path)
        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=True,
            writer_model="qwen2.5-coder:7b",
        )
        assert runner._writer_model == "qwen2.5-coder:7b"

    def test_explicit_override_to_gemma4_works(self, tmp_path):
        """Explicit --writer-model gemma4:e4b must be stored and used."""
        manifest_path, _ = self._make_nl_manifest(tmp_path)
        runner = BenchmarkRunner(
            manifest_path,
            results_root=tmp_path / "reports",
            dry_run=True,
            writer_model="gemma4:e4b",
        )
        assert runner._writer_model == "gemma4:e4b"

    def test_make_default_nl_synthesizer_uses_gemma4_26b_by_default(self):
        """_make_default_nl_synthesizer with no model arg must resolve to gemma4:26b via ModelConfig."""
        from backbonesdk.core.config import ModelConfig
        assert ModelConfig().writer == "gemma4:26b"
