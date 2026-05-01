# BackboneSDK — NL Benchmark Refinement Plan (Cycles 1–6G)

**Baseline:** milestone-1a-cycle1-bounded-candidate (3/3 bounded smoke slice, both systems)
**Claude Code NL baseline:** 3/3 on the same slice (fix synthesised from task description — no edits supplied)
**BackboneSDK NL smoke slice:** 3/3 on the same narrow slice (run\_id: d641b4ff-7d7d-4875-a373-f5f75172749c — planner, writer, reviewer, verifier; no edits supplied)
**Scope:** Cycles 1–6G complete. Bounded (3/3), single-file NL (3/3 smoke, 8/8 broader), two-file multi-file NL (4/4), whole-fixture discovery NL (4/4), harder whole-fixture discovery NL (4/4), repo-derived Cycle 6 bridge (1/6 before repair, 4/6 after repair, 5/6 with `qwen2.5-coder:14b`). The local model study is complete and the default writer has been promoted to 14B. The external SWE-bench bridge now has a recorded single-instance resolve and a completed 3-instance pilot; the active next step is improving official-instance semantic quality and reducing repo-specific environment blockers, not more internal repair micro-optimization or another synthetic slice.
**This is not a full roadmap.** It covers the next focused refinement step only.

---

## 1. Current State After Cycle 1

The bounded Cycle 1 smoke slice is complete and frozen. What is confirmed:

- The `CodePatchWorkflow` four-phase engine (planner → writer → reviewer → verifier) executes correctly end-to-end
- Typed artifact handoff between phases is working
- The verifier phase — `ShellTool` with policy enforcement — is deterministic and correctly measures fixture outcome
- The benchmark harness correctly isolates fixture state (temp copy per task), routes logs to non-tracked output, and produces structured results
- Bounded task execution (caller-supplied `bounded_context.edits`) passes 3/3 on both BackboneSDK and Claude Code baselines

What is also now confirmed (NL path):

- Planner NL mode: reads target files and produces a structured `PlanArtifact` from `user_goal` alone
- Writer NL mode: synthesises file content via injectable `synthesizer` callable (defaults to Ollama); confirmed on single-file and two-file tasks
- Benchmark harness NL task type: `NLContext` schema; runner routes full 4-phase workflow with fixture isolation
- BackboneSDK NL smoke slice: 3/3 on the narrow 3-task single-file slice (run\_id: d641b4ff-7d7d-4875-a373-f5f75172749c)
- Claude Code NL baseline: 3/3 on the same slice — both systems have NL results on the narrow smoke slice

What is not yet implemented:

- Remote escalation: `escalation_required` path exists in schema but is never triggered in practice

---

## 2. Goal of the Next Refinement Step

Cycles 1–6 have progressively confirmed NL path robustness: 3-task smoke slice → 8-task single-file broader slice → 4-task two-file multi-file slice → 4-task whole-fixture discovery slice → 4-task harder whole-fixture discovery slice → 6-task repo-derived bridge slice with bounded repair. The bridge slice did not fully pass on the first attempt, but the bounded repair loop improved the result from 1/6 to 4/6.

The next step is to improve repair quality on repo-derived tasks while keeping the same bounded, local, deterministic workflow contract.

The goal is not to produce a general-purpose coding agent. It is to establish the boundary conditions of the current NL synthesis path.

---

## 3. Established NL Capability (Complete)

The following capabilities are implemented and confirmed by the Cycle 1 NL smoke-slice run:

| Capability | Status | Notes |
|---|---|---|
| Planner NL synthesis | **Done** (Phase A) | Reads `target_files`, produces `PlanArtifact` from `user_goal` |
| Writer patch generation | **Done** (Phase B) | Synthesises file content via injectable callable; defaults to Ollama |
| Typed artifact chain | **Done** | All four phases produce typed artifacts end-to-end |
| Harness NL task type | **Done** (Phase A+B) | `NLContext` schema; runner routes full 4-phase workflow; fixture isolation |
| NL benchmark slice | **Done** | 3/3 on narrow 3-task single-file smoke slice |

These are not open priorities. The constraint that bounded and NL results must never be aggregated without explicit labeling remains in force permanently.

---

## 4. Implementation Order

| Step | Status | Notes |
|---|---|---|
| 1. Planner NL synthesis | **Done** (Phase A) | Planner reads `target_files`, produces `PlanArtifact` |
| 2. Writer patch generation | **Done** (Phase B) | Writer synthesises file content via injectable callable; defaults to Ollama |
| 3. Reviewer check | **Done** (unchanged) | Existing reviewer logic applies to NL `WorkArtifact` unchanged |
| 4. Harness NL task type | **Done** (Phase A+B) | `NLContext` schema; runner routes full 4-phase workflow; fixture isolation |
| 5. NL benchmark slice | **Done** | 3/3 on narrow smoke slice (run\_id: d641b4ff-7d7d-4875-a373-f5f75172749c) |
| 6. Broader NL slice | **Done** | 8/8 on single-file slice (run\_id: e0f8d9f9-17f2-4e3d-8c3a-f78b15f268ff) — see `docs/cycle2_nl_single_file_results.md` |
| 7. Multi-file NL slice | **Done** | 4/4 on two-file slice (run\_id: 99e479b6-89be-49d7-83f1-d4199d309ed6) — see `docs/cycle3_nl_multi_file_results.md` |
| 8. Whole-fixture discovery slice | **Done** | Cycle 4: 4/4 on first whole-fixture discovery slice (run\_id: a366efe9-8d37-44b1-afe7-e55214577d47). Manifest: `experiments/benchmark_tasks/cycle4_nl/manifest.json`. Planner enumerated fixture and selected files with no pre-supplied `target_files`. See `docs/cycle4_nl_whole_fixture_results.md`. |
| 9. Harder whole-fixture slice | **Done** | Cycle 5: 4/4 on harder whole-fixture discovery slice. Manifest: `experiments/benchmark_tasks/cycle5_nl/manifest.json`. 8 Python files per fixture (5 distractors vs Cycle 4's 2). See `docs/cycle5_nl_harder_whole_fixture_results.md`. |
| 10. Repo-derived bridge slice | **Done** | Cycle 6: 1/6 on first full run, 4/6 after bounded repair. Manifest: `experiments/benchmark_tasks/cycle6_bridge/manifest.json`. See `docs/cycle6_bridge_results.md`. |
| 11. Local model study | **Done** | Cycle 6G: three-model comparison on Cycle 6 bridge slice. `qwen2.5-coder:14b` reaches **5/6**; promoted to default `ModelConfig.writer`. See `docs/cycle6_model_study.md`. |

Steps 1–11 are complete. The local model study is complete and the default writer has been promoted to `qwen2.5-coder:14b`. The active next step is external benchmark bridge/mapping.

---

## 5. Next Priority — External Benchmark Quality Improvement

The local synthetic and repo-derived benchmark cycles are complete through Cycle 6G, and the SWE-bench bridge has now produced both a single-instance official resolve and a completed 3-instance pilot with mixed outcomes.

The single open priority is:

**Improve official-instance semantic quality and reduce repo-specific environment blockers** before any broader external run, while keeping results narrow and honestly labeled.

**What the external bridge established:**
- `qwen2.5-coder:14b` is the strongest current local model on this machine for the Cycle 6 bridge slice
- `gemma4:e4b` underperforms in this workflow (2/6, frequent empty edits)
- File selection heuristics (Cycles 6D/E) are stable and not the bottleneck
- The `--writer-model` CLI override remains available for future model comparisons
- `psf__requests-3362` is officially resolved 1/1
- The 3-instance pilot completed with 0 resolved, 2 unresolved, and 1 env/build error

**Constraint:** Keep Cycle 1–6G results in separate docs and do not aggregate across cycle scopes. The external SWE-bench results must remain separated into the single-instance milestone and the 3-instance pilot, each with its own scope, model, and date.

**Escalation policy — still absent:** Remote escalation is not implemented. The reviewer may set `escalation_required=True` in its artifact; this is recorded in `BenchmarkResult.notes` and the task outcome is `TaskOutcome.escalated`. No retry or remote call is made. This boundary is correct for the current milestone.

---

## 6. Acceptance Criteria for "Natural-Language Patch v1" — Met

All criteria for the narrow NL patch v1 were met in the Cycle 1 NL smoke-slice run:

1. **Same 3 Cycle 1 tasks passed verifier commands** in NL mode — `user_goal` and `target_files` only, no `bounded_context.edits` supplied. ✓
2. **Full artifact chain intact.** All four phases (planner, writer, reviewer, verifier) produced typed artifacts. `phases_run` is complete in the result. ✓
3. **Fixture not mutated.** Original fixtures remain in "before" state. All writes went to the temp copy. ✓
4. **Dry-run still works.** Bounded dry-run continues to return 0/3. ✓
5. **Results clearly labeled.** NL run carries run\_id d641b4ff-7d7d-4875-a373-f5f75172749c, separate manifest, not aggregated with bounded results. ✓
6. **No out-of-scope file writes.** Writer touched only files in `target_files`. ✓

**The narrow NL acceptance bar is met. Next acceptance bar is broader task coverage.**

---

## 7. Risks and Guardrails

### Risk: Planner synthesis produces hallucinated or wrong edit plans

Local models at 7–9B parameters may produce plausible-sounding but incorrect plans for tasks that require understanding of surrounding code context.

**Guardrail:** Single-file NL pass rate is confirmed (Cycle 2: 8/8). Multi-file pass rate is confirmed at the 2-file level (Cycle 3: 4/4). Further expansion should remain incremental — do not skip to large or loosely scoped fixtures without a deterministic verifier. Wrong plans will fail clearly, not silently.

---

### Risk: Writer produces syntactically broken patches

Model output at write time may include markdown fencing, partial rewrites, or truncated content that breaks the file.

**Guardrail:** Writer must validate that the output file is parseable Python (via `ast.parse` or equivalent) before writing. If validation fails, the phase returns a failed `WorkArtifact` rather than writing broken content. This is a write-time check, not a verifier-time check.

---

### Risk: Bounded benchmark path regresses

Changes to the planner or writer to support NL synthesis may break the bounded execution path if the edit-supply detection is not cleanly separated.

**Guardrail:** Bounded path (`bounded_context.edits` present) must take a distinct code path from NL path. The runner selects the path before invoking the workflow. Add a regression test that runs bounded tasks after NL changes are merged and confirms 3/3 still passes.

---

### Risk: NL and bounded results get conflated in reporting

If a future manifest mixes bounded and NL tasks, pass rates become meaningless.

**Guardrail:** `BenchmarkTask` must carry a `execution_mode` field (`bounded` or `natural_language`). The summary report must break pass rates down by execution mode. Cross-mode aggregates are explicitly forbidden in the report generator.

---

### Risk: Scope creep into autonomous behavior

NL synthesis is a step toward more capable execution, but the same step that enables synthesis can enable uncontrolled behavior (writing arbitrary files, running arbitrary commands).

**Guardrail:** The `target_files` constraint is enforced by the benchmark harness and must also be enforced inside the workflow engine — not just checked at the harness boundary. Policy-controlled `ShellTool` execution and the no-file-creation constraint from the comparison contract must be preserved unconditionally.

---

*This document tracks NL refinement steps from Cycle 1 through Cycle 6G. Steps 1–11 are complete. The local model study is complete; the default writer is `qwen2.5-coder:14b`. The active next step is external benchmark bridge/mapping.*
