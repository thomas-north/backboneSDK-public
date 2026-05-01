# BackboneSDK Benchmark Cycle 3 — First Multi-File NL Result

**Manifest:** `experiments/benchmark_tasks/cycle3_nl/manifest.json`
**Execution mode:** Natural-language only (`nl_context` — no caller-supplied edits)
**Scope:** First multi-file slice — 4 tasks, exactly 2 target files per task

---

## Dry-Run Result (Fixture Baseline)

| | |
|---|---|
| run\_id | 7cdb8aef-1d1b-4286-be49-fb9419cc7dad |
| total | 4 |
| passed | 0 |
| failed | 4 |
| skipped | 0 |
| error | 0 |

Dry-run 0/4 is the correct baseline: all fixtures are in intentional "before" state with verifier failing. This confirms the multi-file fixtures are honest — no trivially-passing tasks.

---

## Full NL Run Result

| | |
|---|---|
| run\_id | 99e479b6-89be-49d7-83f1-d4199d309ed6 |
| total | 4 |
| passed | 4 |
| failed | 0 |
| skipped | 0 |
| error | 0 |

All 4 tasks ran the full four-phase workflow: planner → writer → reviewer → verifier.

---

## Per-Task Outcomes

| Task ID | Pattern | Target files | Phases run | Outcome |
|---|---|---|---|---|
| c3-001 | Two broken source files (cross-module) | src/math_ops.py, src/calculator.py | planner, writer, reviewer, verifier | passed |
| c3-002 | Broken impl + wrong test assertion | src/string_ops.py, tests/test_string_ops.py | planner, writer, reviewer, verifier | passed |
| c3-003 | Two broken source files (cross-module) | src/validator.py, src/grade_calculator.py | planner, writer, reviewer, verifier | passed |
| c3-004 | Broken config + broken client consumer | src/config.py, src/client.py | planner, writer, reviewer, verifier | passed |

---

## Task Composition

| Task ID | Fixture | Bug pattern | Two-file necessity |
|---|---|---|---|
| c3-001 | bt-c3-001-calculator-bugfix | `multiply()` returns `a+b`; `compound()` adds directly instead of calling multiply | Fixing math_ops only: compound still wrong. Fixing calculator only: multiply still wrong. |
| c3-002 | bt-c3-002-title-case-impl-test | impl uses `s.upper()`; test_mixed asserts wrong expected value | Fixing impl only: test_mixed still fails. Fixing test only: test_basic/test_single still fail. |
| c3-003 | bt-c3-003-grade-calculator | `is_valid_score()` always returns True; grade A threshold is 95 not 90 | Fixing validator only: grade A boundary still wrong. Fixing grade_calculator only: invalid scores no longer raise. |
| c3-004 | bt-c3-004-config-client | `get_timeout()` returns None; `get_retries()` raises; client multiplies timeout by 1000 | Fixing config only: client still multiplies → 30000 ≠ 30. Fixing client only: None still propagates. |

---

## Fixture Integrity

- Dry-run confirmed 0/4 before state — no trivially-passing fixtures.
- All writes went to temp copies; original fixtures were not mutated.
- Each task genuinely requires both files to be correct: fixing either file alone leaves at least one test still failing.

---

## Interpretation

- BackboneSDK achieved **4/4** on the first multi-file NL slice, running the full four-phase `CodePatchWorkflow` (planner → writer → reviewer → verifier) with no caller-supplied edits.
- This is the first benchmark result where the NL path was required to read, reason about, and synthesise edits across two files in a single workflow run.
- **This result is narrow.** All 4 tasks target exactly 2 files. No task involves more than 2 files, no cross-repository dependencies, no package installs, and no generated setup.
- **This is not evidence of general-purpose multi-file or cross-module coding capability.** The tasks are purpose-built, self-contained, and constrained to deterministic Python verifiers.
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
| **BackboneSDK NL (Cycle 3)** | **4-task two-file slice** | **4/4** | **Natural-language** |

---

## Limitation Statement

This document records the first multi-file result: 4 tasks, 2 files each. Broader capability claims would require:
- Tasks with 3+ files or cross-module dependency chains
- Tasks where the planner must discover which files to edit (not pre-specified in `target_files`)
- Larger or less self-contained codebases
- Results from multiple environment or model configurations

**Next step:** Cycle 4 addresses the `target_files` gap — see `docs/cycle4_nl_whole_fixture_results.md` for the first whole-fixture discovery result (4/4, `discovery_mode=whole_fixture`, empty `target_files`).
