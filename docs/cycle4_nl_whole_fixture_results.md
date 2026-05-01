# BackboneSDK Benchmark Cycle 4 — First Whole-Fixture Discovery NL Result

**Manifest:** `experiments/benchmark_tasks/cycle4_nl/manifest.json`
**Execution mode:** Natural-language only (`nl_context` — no caller-supplied edits)
**Scope:** First whole-fixture discovery slice — 4 tasks, `discovery_mode=whole_fixture`, empty `target_files`

---

## Dry-Run Result (Fixture Baseline)

| | |
|---|---|
| run\_id | d563d147-bd73-4cbd-941f-9b9dc674be63 |
| total | 4 |
| passed | 0 |
| failed | 4 |
| skipped | 0 |
| error | 0 |

Dry-run 0/4 is the correct baseline: all fixtures are in intentional "before" state with verifier failing. This confirms the whole-fixture discovery fixtures are honest — no trivially-passing tasks.

---

## Full NL Run Result

| | |
|---|---|
| run\_id | a366efe9-8d37-44b1-afe7-e55214577d47 |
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
| c4-001 | bt-c4-001-inventory-tracker | planner, writer, reviewer, verifier | passed |
| c4-002 | bt-c4-002-text-pipeline | planner, writer, reviewer, verifier | passed |
| c4-003 | bt-c4-003-scoreboard | planner, writer, reviewer, verifier | passed |
| c4-004 | bt-c4-004-event-queue | planner, writer, reviewer, verifier | passed |

---

## Task Composition

| Task ID | Bug pattern | Edit files | Distractor files |
|---|---|---|---|
| c4-001 | `add_item()` subtracts instead of adds; `get_stock()` returns -1 for unknown items instead of 0 | src/inventory.py, src/store.py | src/formatter.py, src/logger.py |
| c4-002 | `count_words()` returns character count; `summarize()` counts spaces in chars field | src/tokenizer.py, src/pipeline.py | src/stopwords.py, src/formatter.py |
| c4-003 | `average()` adds +1 off-by-one; `top_n()` sorts ascending instead of descending | src/scorer.py, src/leaderboard.py | src/exporter.py, src/models.py |
| c4-004 | `pop()` returns last item (LIFO) instead of first (FIFO); `dispatch()` reads wrong event field | src/event_queue.py, src/dispatcher.py | src/logger.py, src/metrics.py |

Each fixture contains 5 Python files: 2 edit-required, 2 distractors, 1 test file. Fixing only one of the two edit-required files leaves at least one test still failing.

---

## Discovery Mode

All 4 tasks use `discovery_mode=whole_fixture` with `target_files=[]` in the manifest. The planner:

1. Enumerates all `.py` files in the fixture (excluding `__pycache__`, hidden paths, `logs/`)
2. Invokes the file selector (structured generation via the provider interface) with the task goal and candidate list
3. Validates selected files against the candidate set; drops any files outside it
4. Proceeds with the validated selection as `PlanArtifact.target_files`

The writer operates only on the files the planner selected — no pre-supplied file list from the manifest.

---

## Fixture Integrity

- Dry-run confirmed 0/4 before state — no trivially-passing fixtures.
- All writes went to temp copies; original fixtures were not mutated.
- Each task genuinely requires both files to be correct: fixing either file alone leaves at least one test still failing.
- Each fixture has more candidate `.py` files than the 2 edit targets, making file selection a non-trivial discrimination task.

---

## Interpretation

- BackboneSDK achieved **4/4** on the first whole-fixture discovery NL slice, running the full four-phase `CodePatchWorkflow` (planner → writer → reviewer → verifier) with no caller-supplied edits and no pre-specified `target_files`.
- This is the first benchmark result where the planner was required to enumerate the fixture, discriminate edit-required files from distractors, and select the correct files before synthesising edits.
- **This result is narrow.** All 4 tasks target exactly 2 files per fixture, with purpose-built self-contained fixtures and deterministic Python verifiers. The fixtures are small, local, and have no external dependencies.
- **This is not evidence of broad file-discovery or general-purpose coding capability.** The tasks are constructed so that the edit files have clearly bug-indicating names and logic. Discrimination difficulty is low.
- Remote escalation is not implemented. The escalation path exists in schema but is never triggered.
- Results must not be aggregated across execution modes (bounded vs NL) or across cycle scopes.

---

## Relationship to Prior Results

| Result | Scope | Pass rate | Execution mode |
|---|---|---|---|
| BackboneSDK bounded (Cycle 1) | 3-task smoke slice | 3/3 | Bounded (caller-supplied edits) |
| Claude Code bounded (Cycle 1) | 3-task smoke slice | 3/3 | Bounded |
| Claude Code NL (Cycle 1) | 3-task smoke slice | 3/3 | Natural-language |
| BackboneSDK NL (Cycle 1) | 3-task smoke slice | 3/3 | Natural-language |
| BackboneSDK NL (Cycle 2) | 8-task single-file slice | 8/8 | Natural-language |
| BackboneSDK NL (Cycle 3) | 4-task two-file slice | 4/4 | Natural-language |
| **BackboneSDK NL (Cycle 4)** | **4-task whole-fixture discovery slice** | **4/4** | **Natural-language** |

---

For the harder Cycle 5 extension of this discovery line, see `docs/cycle5_nl_harder_whole_fixture_results.md`.

## Limitation Statement

This document records the first whole-fixture discovery result: 4 tasks, 2 edit files each, purpose-built fixtures. Broader capability claims would require:

- Tasks where the correct edit files are less obvious from naming and bug description alone
- Larger fixtures with more distractors and deeper directory structure
- Tasks with 3+ required edit files discovered by the planner
- Tasks drawn from real codebases rather than constructed fixtures
- Results from multiple environment or model configurations
