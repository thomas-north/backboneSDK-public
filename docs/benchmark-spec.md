# Benchmark Specification

Milestone 1A benchmark tasks live under `experiments/benchmark_tasks/` and are driven by manifest directories with `manifest.json`.

## Format

Each benchmark task is a `BenchmarkTask` entry with these fields:
- `task_id`: unique task identifier such as `bt-001`
- `bucket`: one of the Phase 11 buckets, such as `failing_test_bugfix`
- `description`: short human-readable description of the task
- `fixture_dir`: directory path relative to the manifest file that points to the task fixture
- `entry_files`: optional list of files the workflow should open first, relative to the fixture directory
- `expected_outcome`: short human-readable description of the correct result
- `verifier_commands`: shell commands run inside the fixture directory to confirm success
- `workflow`: workflow type, which is `code_patch` in Milestone 1A
- `tags`: optional labels for filtering

The top-level manifest is a `BenchmarkManifest` with `schema_version`, `description`, and `tasks`.

The runner stores results per run in `experiments/reports/<run_id>/`.

Cycle 1 has two separate manifests:
- bounded slice: `experiments/benchmark_tasks/cycle1_manifest.json`
- NL slice: `experiments/benchmark_tasks/cycle1_nl/manifest.json`

## Execution Modes

Dry-run mode:
- runs the verifier/reporting path
- skips model-driven phases
- is the safest local verification mode when Ollama is unavailable

Full mode:
- requires a live Ollama instance
- exercises the actual workflow path more completely
- is not required for the documented CI-equivalent local check
- can run the Cycle 1 NL slice from `experiments/benchmark_tasks/cycle1_nl/`

## Local Commands

Run the default suite:

```bash
backbonesdk benchmark --suite-path experiments/benchmark_tasks
```

Run the NL Cycle 1 slice:

```bash
backbonesdk benchmark --suite-path experiments/benchmark_tasks/cycle1_nl --full
```

Write reports to a custom directory:

```bash
backbonesdk benchmark --suite-path experiments/benchmark_tasks --reports-path /tmp/backbonesdk-reports
```

## Output

For each run, the CLI writes:
- `summary.json`
- `summary.md`
- the task-level result records inside the run directory

## Notes

- The benchmark harness is designed for repeatable local evaluation, not live model scoring.
- Dry-run mode is a harness and verifier smoke check, not a full benchmark of model quality.
- The benchmark schema is intentionally bounded to the current Phase 11 contract and should not be treated as a future generalized task format.
- The Cycle 1 NL slice is still narrow: three single-file tasks with explicit target files, not a general coding benchmark.
