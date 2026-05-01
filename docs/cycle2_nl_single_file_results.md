# BackboneSDK Benchmark Cycle 2 — Broader Single-File NL Result

**Manifest:** `experiments/benchmark_tasks/cycle2_nl/manifest.json`
**Execution mode:** Natural-language only (`nl_context` — no caller-supplied edits)
**Scope:** Broader single-file slice — 8 tasks across 6 task types

---

## Run Result

| | |
|---|---|
| run\_id | e0f8d9f9-17f2-4e3d-8c3a-f78b15f268ff |
| total | 8 |
| passed | 8 |
| failed | 0 |
| skipped | 0 |
| error | 0 |

All 8 tasks ran the full four-phase workflow: planner → writer → reviewer → verifier.

---

## Per-Task Outcomes

| Task ID | Task type | Fixture | Target file | Phases run | Outcome |
|---|---|---|---|---|---|
| c2-001 | bugfix | bt-001 | src/math_utils.py | planner, writer, reviewer, verifier | passed |
| c2-002 | bugfix | bt-002 | src/string_utils.py | planner, writer, reviewer, verifier | passed |
| c2-003 | feature addition | bt-004 | src/math_utils.py | planner, writer, reviewer, verifier | passed |
| c2-004 | test-fix | bt-003 | tests/test_counter.py | planner, writer, reviewer, verifier | passed |
| c2-005 | feature addition | bt-005 | src/list_utils.py | planner, writer, reviewer, verifier | passed |
| c2-006 | annotation repair | bt-010 | src/converter.py | planner, writer, reviewer, verifier | passed |
| c2-007 | lint remediation | bt-011 | src/processor.py | planner, writer, reviewer, verifier | passed |
| c2-008 | docstring generation | bt-012 | src/pipeline.py | planner, writer, reviewer, verifier | passed |

---

## Task Type Coverage

| Task type | Count | Verifier |
|---|---|---|
| bugfix | 2 | pytest |
| feature addition | 2 | pytest |
| test-fix | 1 | pytest |
| annotation repair | 1 | pytest + mypy |
| lint remediation | 1 | pytest + ruff |
| docstring generation | 1 | pytest |

---

## Fixture Integrity

- All 8 fixtures had verifier failing in the "before" state — no trivially-passing tasks included.
- All writes went to temp copies; original fixtures were not mutated.
- Excluded fixtures (bt-006, bt-007, bt-008, bt-009): verifier passes in before state (refactors and already-written test suites) — honest exclusion.

---

## Interpretation

- BackboneSDK achieved **8/8** on the broader single-file NL slice using the full four-phase `CodePatchWorkflow` (planner → writer → reviewer → verifier) with no caller-supplied edits.
- This extends the Cycle 1 NL smoke-slice result (3/3) across a wider task set and a broader set of task types: bugfix, feature addition, test-fix, annotation repair, lint remediation, and docstring generation.
- **This result is still single-file only.** All 8 tasks target exactly one file per task. No multi-file or cross-module tasks are included.
- **This is not evidence of general-purpose NL coding capability.** The task class is constrained: single-file, self-contained Python files with deterministic verifier commands.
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
| **BackboneSDK NL (Cycle 2)** | **8-task single-file slice** | **8/8** | **Natural-language** |

---

## Limitation Statement

This document records a single-file result only. Broader capability claims would require:
- Multi-file tasks (e.g., implementation + test file edited together)
- Cross-module tasks (planner must reason across files)
- Tasks outside the self-contained Python single-file class
- Results from multiple environment or model configurations

---

## Next Step

The first multi-file NL benchmark slice (Cycle 3) has been completed: 4/4 passed on 4 tasks with exactly 2 target files each (run\_id: 99e479b6-89be-49d7-83f1-d4199d309ed6). Full result detail: `docs/cycle3_nl_multi_file_results.md`.
