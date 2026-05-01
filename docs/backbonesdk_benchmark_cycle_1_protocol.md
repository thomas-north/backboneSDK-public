# BackboneSDK — Benchmark Cycle 1 Protocol

## Purpose

This document is the **execution protocol for Benchmark Cycle 1** of BackboneSDK.

Benchmark Cycle 1 is the first **internal diagnostic benchmark pass** after Milestone 1A closure.
Its purpose is **not** to make a public claim.  Its purpose is to:

- verify the benchmark candidate is stable,
- establish a clean local baseline for BackboneSDK,
- define the comparison protocol against Claude Code + Sonnet,
- collect a failure taxonomy,
- and drive the first architecture refinement loop.

---

## What Cycle 1 is and is not

### What it is

Cycle 1 is a **bounded workflow benchmark**.  The `code_patch` workflow (v0) requires
caller-supplied edits — that bounded path still uses `bounded_context` with pre-computed
edits that the workflow will apply.

This is honest and intentional: the bounded slice measures whether the planner/writer/reviewer/
verifier phase chain applies a known edit correctly and passes deterministic verifier checks.
The separate NL smoke slice uses the same three fixtures with `nl_context`; it is runnable in
`--full`, but it is still intentionally narrow, single-file, and limited to the 3-task Cycle 1
slice rather than a general coding benchmark.

### What it is not

- Not a general-purpose natural-language code benchmark
- Not a remote/cloud execution benchmark (Cycle 1 is local-only)
- Not a public leaderboard submission
- Not a measurement of model quality in isolation

---

## Bounded task contract

A benchmark task is **bounded-executable** when it carries a `bounded_context` field:

```json
{
  "task_id": "c1-001",
  "bucket": "failing_test_bugfix",
  "description": "Fix the off-by-one error in list_sum().",
  "fixture_dir": "bt-001-list-sum-bugfix",
  "entry_files": ["src/math_utils.py"],
  "expected_outcome": "All three pytest tests pass.",
  "verifier_commands": ["python -m pytest tests/ -q"],
  "workflow": "code_patch",
  "tags": ["cycle1", "smoke"],
  "bounded_context": {
    "edits": [
      {
        "path": "src/math_utils.py",
        "content": "<fixed source>"
      }
    ],
    "target_files": ["src/math_utils.py"],
    "constraints": []
  }
}
```

Tasks with `bounded_context` remain the bounded full-mode path.
Tasks with `nl_context` are now runnable in `--full` mode through the NL smoke slice at
`experiments/benchmark_tasks/cycle1_nl/manifest.json`.
Tasks with neither context remain valid for `--dry-run` (verifier-only) but are **skipped with
an honest note** in `--full` mode.

---

## CLI usage

### Dry-run (default) — verifier commands only, no model phases

```bash
# Run all tasks in the default suite
backbonesdk benchmark

# Run only Cycle 1 smoke slice (dry-run)
backbonesdk benchmark --suite-path experiments/benchmark_tasks \
    --task-ids c1-001,c1-002,c1-003

# Use the dedicated Cycle 1 manifests
backbonesdk benchmark --suite-path experiments/benchmark_tasks/cycle1_nl \
    --reports-path experiments/reports --full
backbonesdk benchmark --suite-path experiments/benchmark_tasks \
    --task-ids c1-001,c1-002,c1-003 --full
```

> `--dry-run` is the default.  It runs `verifier_commands` via the approved ShellTool/policy
> path and records pass/fail.  No model phases run.  Use this for pre-flight checks and
> fixture validation.

### Full mode — bounded workflow execution

```bash
# Run Cycle 1 smoke slice in full mode
backbonesdk benchmark \
    --suite-path experiments/benchmark_tasks \
    --reports-path experiments/reports \
    --task-ids c1-001,c1-002,c1-003 \
    --full
```

> `--full` copies each task's fixture to a temporary directory, runs the four-phase
> `CodePatchWorkflow` (planner → writer → reviewer → verifier), then runs
> `verifier_commands` in the temp dir.  The original fixture is not mutated.
> Tasks without `bounded_context` are skipped with an explanatory note.

### Manifest selection

```bash
# Default suite (12 tasks, dry-run only)
backbonesdk benchmark --suite-path experiments/benchmark_tasks

# Cycle 1 smoke slice manifest (3 bounded tasks, supports --full)
backbonesdk benchmark \
    --suite-path experiments/benchmark_tasks \
    --task-ids c1-001,c1-002,c1-003 \
    --full
```

There is no `--config` flag.  Suite path and task filtering are the only selection mechanisms.

---

## Modes at a glance

| Mode | Flag | Model phases | Fixture mutated | Requires context |
|------|------|--------------|-----------------|-------------------|
| Dry-run | `--dry-run` (default) | No | No | No |
| Full, bounded slice | `--full` | Yes (bounded) | No (temp copy) | `bounded_context` |
| Full, NL slice | `--full` | Yes (NL path) | No (temp copy) | `nl_context` |

---

## Phase 0 — Pre-flight checks

### Required actions

Run in order:

```bash
# From the repo root with the venv active
.venv/bin/python -m pytest tests/unit tests/integration tests/e2e

backbonesdk check

backbonesdk benchmark --suite-path experiments/benchmark_tasks \
    --reports-path experiments/reports
```

### Required outcomes

All of the following must be true before proceeding:

- test suite passes (0 failures)
- `backbonesdk check` reports Ollama as reachable (or is noted as skipped if Ollama is offline)
- dry-run benchmark completes without error
- run artifacts written to `experiments/reports/<run_id>/`

### If any check fails

Stop and classify as: environment / provider / harness / repo-drift.  Do not proceed until resolved.

---

## Phase 1 — Freeze the benchmark candidate

### Required actions

Capture in a benchmark candidate manifest:

- git commit SHA and branch
- date/time of freeze
- Ollama version and installed model list
- per-phase model allocation
- benchmark task slice used
- macOS version and hardware

### Required git step

```bash
git tag -a milestone-1a-benchmark-candidate \
    -m "BackboneSDK Milestone 1A benchmark candidate"
git push origin milestone-1a-benchmark-candidate
```

### Rule

No code or config changes after freeze unless:
- a blocking benchmark bug is found,
- the fix is minimal,
- and the candidate is re-frozen with a new tag.

---

## Phase 2 — Benchmark slices

### Slice A — Cycle 1 smoke slice

**Manifest:** `experiments/benchmark_tasks/cycle1_manifest.json`
**Tasks:** c1-001, c1-002, c1-003 (3 bounded tasks)
**Purpose:** Confirm bounded workflow execution is stable on a minimal set.

Run command:
```bash
backbonesdk benchmark \
    --suite-path experiments/benchmark_tasks \
    --task-ids c1-001,c1-002,c1-003 \
    --reports-path experiments/reports \
    --full
```

### Slice B — Internal dry-run slice

**Manifest:** `experiments/benchmark_tasks/manifest.json`
**Tasks:** All 12 (bt-001 … bt-012) — dry-run (verifier commands only)
**Purpose:** Establish verifier baseline for the full task set before full bounded runs.

Run command:
```bash
backbonesdk benchmark \
    --suite-path experiments/benchmark_tasks \
    --reports-path experiments/reports
```

### Slice C — Extended bounded slice (future)

Not in scope for Cycle 1.  Requires expanding `bounded_context` coverage to more tasks.

---

## Phase 3 — Run BackboneSDK on the smoke slice

### Required actions

Run Slice A (`--full`).  For each task record:

- task ID
- selected workflow
- phases run
- whether escalation occurred
- verifier outcome
- final task outcome
- runtime
- failure reason if not successful

### Required output

- `smoke_slice_results.jsonl` (from `experiments/reports/<run_id>/results/`)
- `smoke_slice_summary.md` (from `experiments/reports/<run_id>/summary.md`)

### Decision rule

If the smoke slice reveals harness instability, logging gaps, or broken artifact passing,
stop and return to closure work before running the internal dev slice.

---

## Phase 4 — Run BackboneSDK on the internal dry-run slice

### Required actions

Run Slice B (dry-run).  For each task log at minimum:

- task identifier
- verifier checks performed
- pass/fail result
- failure class

### Required outputs

- `cycle1_internal_results.jsonl`
- `cycle1_internal_summary.md`
- `cycle1_failure_taxonomy.md`

---

## Phase 5 — Sonnet baseline protocol

### Baseline principle

The baseline must use the same task slice, the same fixture layout, and the same
success criteria as the BackboneSDK run.

### Required baseline data (per task)

- task ID
- model/setup used
- completion status
- verifier/test outcome
- runtime
- notes on quality/fit

### Output

- `sonnet_baseline_results.jsonl`
- `sonnet_baseline_summary.md`

### Rule

Cycle 1 is still valid even if the Sonnet baseline is not fully run on day one.
No comparative public claim should be made until the baseline exists on the same slice.

---

## Phase 6 — Comparison report

### Required sections

1. **Candidate description** — git tag, model allocation, environment, slice used
2. **BackboneSDK result summary** — tasks attempted, passed, failed, escalated, avg runtime
3. **Sonnet baseline summary** — equivalent fields
4. **Failure taxonomy** — use template below
5. **Architectural observations** — where BackboneSDK is strong, where it loses badly
6. **Recommended next refinement sprint** — top 3–5 changes justified by evidence

### Required output

- `cycle1_comparison_report.md`

---

## Failure taxonomy template

```md
## Failure: <task_id>

- Category:
- Phase where failure became visible:
- Root cause hypothesis:
- Was the failure primarily:
  - model-related
  - routing-related
  - memory-related
  - verifier-related
  - harness/config-related
- Proposed next action:
- Severity:
```

---

## Phase 7 — Decide the next step

### Decision categories

**Outcome A — Go to refinement**
Choose if: benchmark ran cleanly, failures are architectural/systemic, high-leverage fixes are obvious.

**Outcome B — Repeat closure work**
Choose if: dominated by harness instability, logging/reporting incomplete, or outputs untrustworthy.

**Outcome C — Prepare Cycle 2**
Choose only if: Cycle 1 ran cleanly, Sonnet baseline exists, system is stable for another pass.

### Rule

Do not move to any public benchmark or investor-facing claim from Cycle 1 alone.

---

## Cycle 1 smoke slice — exact command sequence

```bash
# 1. Activate venv
source .venv/bin/activate

# 2. Confirm test suite passes
python -m pytest tests/unit tests/integration tests/e2e -q

# 3. Dry-run pre-flight on default suite
backbonesdk benchmark \
    --suite-path experiments/benchmark_tasks \
    --reports-path experiments/reports

# 4. Run Cycle 1 smoke slice in full (bounded) mode
backbonesdk benchmark \
    --suite-path experiments/benchmark_tasks \
    --task-ids c1-001,c1-002,c1-003 \
    --reports-path experiments/reports \
    --full

# 5. Inspect results
ls experiments/reports/
cat experiments/reports/<run_id>/summary.md
```

---

## Limitations known at Cycle 1

| Limitation | Impact | Future work |
|------------|--------|-------------|
| `code_patch` v0 requires caller-supplied edits | Cannot benchmark open-ended synthesis | Phase 12+: model-driven planner/writer |
| No remote escalation | Escalation path not exercised in Cycle 1 | Remote provider integration |
| `bounded_context` edits are pre-computed | Measures workflow correctness, not model quality | Future: model-generated edits |
| Verifier uses task `verifier_commands` only | VerifierPhase pytest-collect differs from task verifiers | Align VerifierPhase with task verifiers |

---

## Required artifacts for Cycle 1 completion

Benchmark Cycle 1 is complete only when all of the following exist:

- [ ] benchmark candidate tag
- [ ] benchmark candidate manifest
- [ ] smoke slice results (`--full` run on c1-001…c1-003)
- [ ] internal dry-run slice results (bt-001…bt-012)
- [ ] Sonnet baseline protocol document
- [ ] comparison report
- [ ] failure taxonomy report
- [ ] next refinement recommendation

---

## Strategic guardrails

Keep asking:

- Is this a benchmark-readiness action or a new feature?
- Is this a trustworthy measurement step or just score chasing?
- Are we preserving fixture reproducibility?
- Are we keeping Cycle 1 diagnostic rather than promotional?
- Does the `bounded_context` for this task honestly represent the v0 contract?
