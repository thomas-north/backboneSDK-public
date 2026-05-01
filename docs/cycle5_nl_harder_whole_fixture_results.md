# BackboneSDK Benchmark Cycle 5 - Harder Whole-Fixture Discovery NL Result

**Manifest:** `experiments/benchmark_tasks/cycle5_nl/manifest.json`
**Execution mode:** Natural-language only (`nl_context` - no caller-supplied edits)
**Scope:** Harder whole-fixture discovery slice - 4 tasks, `whole_fixture`, empty `target_files`

---

## Dry-Run Result (Fixture Baseline)

| | |
|---|---|
| run_id | 1a5c8e99-2740-4e9f-94cc-31a11ecaa1c3 |
| total | 4 |
| passed | 0 |
| failed | 4 |
| skipped | 0 |
| error | 0 |

Dry-run 0/4 is the expected baseline: the fixtures are intentionally in "before" state and the verifier fails. This confirms the harder whole-fixture discovery slice is honest.

---

## Full NL Run Result

| | |
|---|---|
| run_id | a02543f0-718b-4313-a01a-095b81136d7b |
| total | 4 |
| passed | 4 |
| failed | 0 |
| skipped | 0 |
| error | 0 |

All 4 tasks ran the full four-phase workflow: planner → writer → reviewer → verifier.

---

## Per-Task Outcomes

| Task ID | Fixture | Phases run | Outcome |
|---|---|---|---|
| c5-001 | bt-c5-001-report-builder | planner, writer, reviewer, verifier | passed |
| c5-002 | bt-c5-002-user-registry | planner, writer, reviewer, verifier | passed |
| c5-003 | bt-c5-003-task-scheduler | planner, writer, reviewer, verifier | passed |
| c5-004 | bt-c5-004-metric-tracker | planner, writer, reviewer, verifier | passed |

---

## Task Composition

| Task ID | Bug pattern | Edit files | Distractor files |
|---|---|---|---|
| c5-001 | report builder wires the wrong summary field and forgets a required header | src/report_builder.py, src/summary.py | src/formatter.py, src/logger.py, src/analytics.py, src/cache.py, src/helpers.py |
| c5-002 | user registry returns stale entries and mishandles duplicate insertion | src/user_registry.py, src/registry_store.py | src/formatter.py, src/logger.py, src/cache.py, src/analytics.py, src/helpers.py |
| c5-003 | task scheduler sorts priorities incorrectly and schedules the wrong next job | src/task_scheduler.py, src/queue_manager.py | src/formatter.py, src/logger.py, src/cache.py, src/analytics.py, src/helpers.py |
| c5-004 | metric tracker records the wrong counter and drops a required gauge update | src/metric_tracker.py, src/metrics_store.py | src/formatter.py, src/logger.py, src/cache.py, src/analytics.py, src/helpers.py |

Each fixture contains 8 Python files: 2 edit-required, 5 distractors, 1 test file. This is a step up from Cycle 4's 5-file fixtures (2 edit-required, 2 distractors, 1 test).

---

## Discovery Mode

All 4 tasks use `whole_fixture` discovery with `target_files=[]` in the manifest. The planner:

1. Enumerates all `.py` files in the fixture, excluding `__pycache__`, hidden paths, and `logs/`
2. Filters candidate files to the fixture-local Python set
3. Selects edit files from the candidate set based on the task goal and fixture content
4. Proceeds with the selected files as `PlanArtifact.target_files`

The writer operates only on the files the planner selected. The manifest does not pre-supply target files.

---

## Fixture Integrity

- Dry-run confirmed 0/4 before state, so the fixtures do not trivially pass.
- All writes went to temp copies; the original fixtures were not mutated.
- Each task still requires exactly 2 edit files to be correct.
- The extra distractors make file selection harder than Cycle 4, but the tasks remain purpose-built and local.

---

## Interpretation

- BackboneSDK achieved **4/4** on the harder whole-fixture discovery NL slice, running planner → writer → reviewer → verifier with no caller-supplied edits and no pre-specified `target_files`.
- The slice is harder than Cycle 4 because each fixture contains more distractors and more Python files overall, increasing discovery pressure without changing the 2-edit-file constraint.
- **This is still a narrow discovery result.** The tasks are self-contained fixtures with deterministic Python verifiers.
- **This is not evidence of general-purpose coding capability.** The fixtures remain purpose-built, local, and single-repo.
- Remote escalation is still not implemented.
- Results must not be aggregated across execution modes or cycle scopes.

---

## Relationship to Prior Results

| Result | Scope | Pass rate | Execution mode |
|---|---|---|---|
| BackboneSDK bounded (Cycle 1) | 3-task smoke slice | 3/3 | Bounded (caller-supplied edits) |
| BackboneSDK NL (Cycle 1) | 3-task smoke slice | 3/3 | Natural-language |
| BackboneSDK NL (Cycle 2) | 8-task single-file slice | 8/8 | Natural-language |
| BackboneSDK NL (Cycle 3) | 4-task two-file slice | 4/4 | Natural-language |
| BackboneSDK NL (Cycle 4) | 4-task whole-fixture discovery slice | 4/4 | Natural-language |
| **BackboneSDK NL (Cycle 5)** | **4-task harder whole-fixture discovery slice** | **4/4** | **Natural-language** |

See `docs/cycle6_bridge_results.md` for the next repo-derived bridge result and the bounded repair-loop improvement from 1/6 to 4/6.

---

## Limitation Statement

This document records a harder discovery result, not a general coding benchmark. The slice is still:

- local-only
- deterministic verifier based
- single-repo
- purpose-built around 2 edit files per fixture
- limited to the 4-task Cycle 5 discovery slice

Broader capability claims would require larger and less obvious fixtures, deeper directory structures, more required edit files, and evaluation across real codebases.
