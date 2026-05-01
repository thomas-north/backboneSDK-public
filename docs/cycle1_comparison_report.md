# BackboneSDK Benchmark Cycle 1 — Comparison Report (Draft)

**Candidate tag:** milestone-1a-cycle1-bounded-candidate
**Candidate commit:** e8c28c7f6a3ddc4c7ff7fa41e8cfe12426068262
**Report scope:** Bounded smoke slice — 3 tasks, code\_patch v0 contract; Claude Code NL baseline and BackboneSDK NL smoke-slice result appended

---

## 1. Candidate Description

This report covers the Milestone 1A Cycle 1 bounded benchmark slice. The benchmark exercises the `code_patch` v0 workflow contract: a caller-supplied edit payload is applied to a fresh copy of a task fixture, then verifier commands (pytest) are run to determine pass/fail. No open-ended code generation or natural-language synthesis is involved.

**Execution model:**

| Dimension | Detail |
|---|---|
| Workflow | `CodePatchWorkflow` — four-phase: planner → writer → reviewer → verifier |
| Edit supply | Caller-supplied (`bounded_context.edits`) — no synthesis from task description |
| Isolation | Fresh `shutil.copytree` to temp dir per task; original fixture unchanged |
| Verifier | `pytest` run via `ShellTool` with policy enforcement |
| Fixture state | "Before" (broken) — dry-run 0/3 expected; full bounded run measures fix correctness |

**Environment:**

| | |
|---|---|
| OS | macOS 14.8.4 |
| Hardware | Apple M3 Pro |
| Memory | 18 GB |
| Ollama | 0.20.2 |

**Pinned local models (BackboneSDK):**

| Role | Model |
|---|---|
| writer | qwen2.5-coder:7b |
| planner | qwen3.5:9b |
| reviewer | qwen3.5:9b |
| verifier | qwen2.5-coder:7b |
| compactor/router | qwen3.5:4b |

---

## 2. BackboneSDK Bounded Smoke-Slice Result

**Manifest:** `experiments/benchmark_tasks/cycle1_manifest.json`

### Dry-run (fixture baseline — verifier only, no edits applied)

| | |
|---|---|
| run\_id | ec65d75b-4478-4766-9ce2-bb29df61b035 |
| total | 3 |
| passed | 0 |
| failed | 3 |
| skipped | 0 |
| error | 0 |

Dry-run 0/3 is the correct baseline: fixtures are in intentional "before" (broken) state. This confirms verifier commands are live and measuring real outcomes.

### Full bounded run (CodePatchWorkflow — four-phase)

| | |
|---|---|
| run\_id | 273397d8-c446-43cd-a379-ef5a3377fb1d |
| total | 3 |
| passed | 3 |
| failed | 0 |
| skipped | 0 |
| error | 0 |

**Per-task:**

| Task | Description | Outcome |
|---|---|---|
| c1-001 | Fix off-by-one in `list_sum()` | passed |
| c1-002 | Fix `reverse_words()` word-order reversal | passed |
| c1-003 | Add `clamp()` with boundary tests | passed |

---

## 3. Claude Code Bounded Baseline Result

**Surface:** Claude Code (CLI)
**Model:** Claude Sonnet 4.6
**Effort:** low
**Thinking:** off

**Comparison contract enforced:**
- Same bounded Cycle 1 manifest slice
- Same fixture starting state
- Same verifier commands
- Same bounded edit payload semantics
- One fresh temp copy per task
- No manual repair prompts
- No file creation allowed
- No edits outside target file

**Per-task:**

| Task | Outcome |
|---|---|
| c1-001 | passed |
| c1-002 | passed |
| c1-003 | passed |

**Aggregate:**

| | |
|---|---|
| total | 3 |
| passed | 3 |
| failed | 0 |
| invalid | 0 |

---

## 4. Claude Code Natural-Language Baseline Result

**Surface:** Claude Code (CLI)
**Model:** Claude Sonnet 4.6
**Effort:** low
**Thinking:** off

**Comparison contract enforced:**
- Same 3-task fixture slice
- Fresh temp copy per task
- No file creation
- No test edits
- No out-of-scope file edits
- One verifier run per task
- Claude Code allowed to inspect repo and synthesise the fix from task description only — no `bounded_context.edits` supplied

**Per-task:**

| Task | Outcome |
|---|---|
| c1-001 | passed |
| c1-002 | passed |
| c1-003 | passed |

**Aggregate:**

| | |
|---|---|
| total | 3 |
| passed | 3 |
| failed | 0 |
| invalid | 0 |

---

## 5. BackboneSDK Natural-Language Smoke-Slice Result

**Manifest:** `experiments/benchmark_tasks/cycle1_nl/manifest.json`
**Contract:** Natural-language (no caller-supplied edits — planner and writer synthesise the fix from `user_goal` and `target_files`)

| | |
|---|---|
| run\_id | d641b4ff-7d7d-4875-a373-f5f75172749c |
| total | 3 |
| passed | 3 |
| failed | 0 |
| skipped | 0 |
| error | 0 |

**Per-task:**

| Task | Description | Phases Run | Outcome |
|---|---|---|---|
| c1-001 | Fix off-by-one in `list_sum()` | planner, writer, reviewer, verifier | passed |
| c1-002 | Fix `reverse_words()` word-order reversal | planner, writer, reviewer, verifier | passed |
| c1-003 | Add `clamp()` with boundary tests | planner, writer, reviewer, verifier | passed |

**Limitation:** This is a narrow, single-file, 3-task smoke slice. It is not evidence of general-purpose NL coding capability. Each task involves a targeted, isolated change in a self-contained Python file — a constrained task class chosen to make the initial NL run tractable.

---

## 6. Side-by-Side Comparison

### Bounded contract

| Task | BackboneSDK (full bounded) | Claude Code (bounded baseline) |
|---|---|---|
| c1-001 | passed | passed |
| c1-002 | passed | passed |
| c1-003 | passed | passed |
| **Total passed** | **3 / 3** | **3 / 3** |
| **Total failed** | 0 | 0 |

| Dimension | BackboneSDK | Claude Code |
|---|---|---|
| Executor | CodePatchWorkflow (four-phase, local Ollama) | Claude Code CLI (Sonnet 4.6) |
| Edit supply | Bounded (`bounded_context.edits`) | Bounded (same payload) |
| Isolation | `tempfile.TemporaryDirectory` + `shutil.copytree` | Per-task temp copy |
| Verifier | ShellTool + policy | Same verifier commands |
| Model backend | qwen2.5-coder:7b / qwen3.5:9b (local) | Claude Sonnet 4.6 (Claude Code CLI) |

### Natural-language contract

| Task | Claude Code (NL baseline) | BackboneSDK (NL smoke slice) |
|---|---|---|
| c1-001 | passed | passed |
| c1-002 | passed | passed |
| c1-003 | passed | passed |
| **Total passed** | **3 / 3** | **3 / 3** |

| Dimension | BackboneSDK (NL) | Claude Code (NL) |
|---|---|---|
| Executor | CodePatchWorkflow (four-phase, local Ollama) | Claude Code CLI (Sonnet 4.6) |
| Edit supply | None — synthesised from `user_goal` + `target_files` | None — synthesised from task description |
| Isolation | `tempfile.TemporaryDirectory` + `shutil.copytree` | Per-task temp copy |
| Model backend | qwen2.5-coder:7b / qwen3.5:9b (local) | Claude Sonnet 4.6 (Claude Code CLI) |
| Scope | Narrow 3-task single-file smoke slice | Same 3-task slice |

---

## 7. Interpretation

- BackboneSDK and Claude Code both achieved **3/3** on the bounded Cycle 1 smoke slice. This demonstrates parity on the bounded v0 patch-application contract: both systems correctly applied caller-supplied edits and satisfied verifier commands.
- Claude Code achieved **3/3** on the natural-language smoke slice, synthesising the fix from task description alone without a supplied edit payload.
- BackboneSDK achieved **3/3** on the same narrow NL smoke slice (run\_id: d641b4ff-7d7d-4875-a373-f5f75172749c), running the full four-phase workflow — planner, writer, reviewer, verifier — with no caller-supplied edits.
- **This NL parity result is narrow.** All three tasks are single-file, targeted, isolated changes in self-contained Python files. This is the task class for which the NL path was designed and tested. It is not evidence of general-purpose NL coding capability.
- The bounded contract removes edit synthesis from scope; it isolates patch-application fidelity, fixture handling, and verifier-command compliance. These are different capabilities and their results must not be aggregated with NL results.
- Dry-run 0/3 confirms the fixture baseline is honest: verifiers are live and initially failing, not trivially passing.

---

## 8. Limitations and Fairness Notes

| Limitation | Detail |
|---|---|
| Bounded contract only (BackboneSDK) | BackboneSDK edits are caller-supplied. BackboneSDK is not synthesising a fix from natural language in any result recorded here. |
| NL result scope | BackboneSDK NL 3/3 is on the narrow 3-task single-file smoke slice only. It cannot be used to rank systems on open-ended or multi-file NL coding tasks. |
| 3-task slice | The smoke slice is too small to draw general conclusions. Results should be read as a sanity-check, not a performance ranking. |
| No remote escalation | BackboneSDK does not implement remote escalation in Milestone 1A. Escalation paths are out of scope for this cycle. |
| Single environment | Results are from a single machine (Apple M3 Pro, macOS 14.8.4). Cross-environment variance is not characterised. |
| Model pinning | BackboneSDK results depend on pinned local model versions. Different Ollama model versions may produce different outcomes. |
| No latency or cost comparison | This report covers correctness only. Latency, token cost, and resource usage were not captured. |

---

## 9. Subsequent Results

The Cycle 1 bounded and NL smoke slices are now complete. BackboneSDK has since been benchmarked on a broader single-file NL slice (Cycle 2):

- **Cycle 2 broader NL slice:** BackboneSDK 8/8 on 8 single-file tasks (bugfix, test-fix, feature addition, annotation repair, lint remediation, docstring generation)
- Full result detail: `docs/cycle2_nl_single_file_results.md`

This Cycle 1 report covers only the 3-task smoke slice and is frozen. Cycle 2 results are recorded separately.
