# BackboneSDK Cycle 6 — Model Study

**Manifest:** `experiments/benchmark_tasks/cycle6_bridge/manifest.json`
**Scope:** Same 6-task repo-derived bridge slice as Cycle 6
**Purpose:** Compare three local Ollama models on the same slice to identify the strongest local writer path and inform the default model choice.

---

## Dry-Run Baseline

| | |
|---|---|
| run\_id | e6c95b5b-5be8-444f-a043-071cc18c365f |
| total | 6 |
| passed | 0 |
| failed | 6 |

All 6 fixtures in before-state. Confirms the bridge slice is honest — no trivially-passing tasks.

---

## Three-Model Full Run Comparison

| Model | Passed | Failed | Pass rate | run\_id |
|---|---:|---:|---|---|
| `qwen2.5-coder:7b` (prior default) | 3 | 3 | 50% | `3b7c21e3-abfd-46a9-befa-bf51c904dbb7` |
| `qwen2.5-coder:14b` | **5** | **1** | **83%** | `80947c21-c922-44aa-ad41-c836768ec6a3` |
| `gemma4:e4b` | 2 | 4 | 33% | `955539f0-8752-467c-b086-68447dc12685` |

---

## Per-Task Outcome Comparison

| Task | 7b (prior default) | 14b | gemma4:e4b |
|---|---|---|---|
| c6-001 argparse-metavar | failed (3 attempts) | **passed** (repair, attempt 3) | **passed** (repair, attempt 3) |
| c6-002 pathlib-empty-match | **passed** (attempt 1) | **passed** (attempt 1) | **passed** (repair, attempt 3) |
| c6-003 pathlib-kwargs | failed (3 attempts) | **passed** (attempt 1) | failed (3 attempts) |
| c6-004 pathlib-relative-to | **passed** (attempt 1) | failed (3 attempts) | failed (3 attempts) |
| c6-005 argparse-usage | failed (3 attempts) | **passed** (repair, attempt 2) | failed (3 attempts) |
| c6-006 normaldist-properties | **passed** (attempt 1) | **passed** (attempt 1) | failed (3 attempts) |

---

## Per-Task Detail

### `qwen2.5-coder:7b` (prior default)

| Task | attempts | repair | selected\_target\_files | edited\_files |
|---|---:|---|---|---|
| c6-001 | 3 | yes | `lib/argparse.py`, `lib/formatter.py` | both |
| c6-002 | 1 | no | `lib/pathlib.py`, `lib/matchers.py` | both |
| c6-003 | 3 | yes | `lib/pathlib.py`, `lib/builder.py` | both |
| c6-004 | 1 | no | `lib/pathlib.py`, `lib/relative.py` | both |
| c6-005 | 3 | yes | `lib/argparse.py`, `lib/usage.py` | both |
| c6-006 | 1 | no | `lib/statistics.py`, `lib/descriptive.py` | both |

### `qwen2.5-coder:14b`

| Task | attempts | repair | selected\_target\_files | edited\_files |
|---|---:|---|---|---|
| c6-001 | 3 | yes | `lib/argparse.py`, `lib/formatter.py` | both |
| c6-002 | 1 | no | `lib/pathlib.py`, `lib/matchers.py` | both |
| c6-003 | 1 | no | `lib/pathlib.py`, `lib/builder.py` | both |
| c6-004 | 3 | yes | `lib/pathlib.py`, `lib/relative.py` | both |
| c6-005 | 2 | yes | `lib/argparse.py`, `lib/usage.py` | both |
| c6-006 | 1 | no | `lib/statistics.py`, `lib/descriptive.py` | both |

### `gemma4:e4b`

| Task | attempts | repair | selected\_target\_files | edited\_files |
|---|---:|---|---|---|
| c6-001 | 3 | yes | `lib/argparse.py`, `lib/formatter.py` | `lib/formatter.py` only |
| c6-002 | 3 | yes | `lib/pathlib.py`, `lib/matchers.py` | `lib/pathlib.py` only |
| c6-003 | 3 | yes | `lib/pathlib.py`, `lib/builder.py` | `lib/builder.py` only |
| c6-004 | 3 | yes | `lib/pathlib.py`, `lib/relative.py` | none |
| c6-005 | 3 | yes | `lib/argparse.py`, `lib/usage.py` | none |
| c6-006 | 3 | yes | `lib/statistics.py`, `lib/descriptive.py` | none |

---

## Interpretation

**`qwen2.5-coder:14b` is the strongest current local model on this machine for the Cycle 6 bridge slice.**

- Improves 3 tasks vs the 7b default (c6-001, c6-003, c6-005) through better first-pass synthesis and repair
- Drops 1 task vs 7b (c6-004) — both models edit the correct files; the regression is semantic, not a selection error
- File selection is clean across all runs: exactly 2 source files per task, no test-file drift (Cycle 6D/E heuristics holding)

**`gemma4:e4b` underperforms on this workflow.**

- Frequently produces no edits or edits only one of the two required files
- Does not follow the full-file replacement synthesis prompt reliably in this workflow
- All 6 tasks required repair attempts; only 2 passed

**Model promotion:** Based on this study, `qwen2.5-coder:14b` was promoted to the default `ModelConfig.writer` in `backbonesdk/core/config.py`. The `--writer-model` CLI override remains available to revert or try alternative models.

---

## Limitation Statement

- This is a narrow 6-task repo-derived benchmark slice, not a public benchmark
- All tasks come from a single cpython bug-fix corpus (argparse, pathlib, statistics modules)
- Results reflect one run per model on one machine — no repetition or cross-environment validation
- The slice is fully deterministic and local; no remote escalation is involved
- This is not evidence of public-benchmark parity or general-purpose coding capability
- Results must not be aggregated with Cycles 1–5 synthetic slice results

---

## Relationship to Cycle 6 Bridge Results

The repair-loop story (1/6 → 4/6 with `qwen2.5-coder:7b`) is recorded separately in `docs/cycle6_bridge_results.md`. This document covers only the model-comparison extension.
