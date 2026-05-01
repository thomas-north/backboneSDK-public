# BackboneSDK Benchmark Cycle 1 — Candidate Note

**Candidate tag:** milestone-1a-cycle1-bounded-candidate
**Commit:** e8c28c7f6a3ddc4c7ff7fa41e8cfe12426068262

---

## Environment

| | |
|---|---|
| OS | macOS 14.8.4 |
| Hardware | Apple M3 Pro |
| Memory | 18 GB |
| Ollama | 0.20.2 |

## Pinned local models

| Role | Model |
|---|---|
| writer | qwen2.5-coder:7b |
| planner | qwen3.5:9b |
| reviewer | qwen3.5:9b |
| verifier | qwen2.5-coder:7b |
| compactor/router | qwen3.5:4b |

---

## Validation

| Check | Result |
|---|---|
| Test suite | 384 passed |
| Ollama reachable | yes |
| Required models available | yes |

---

## Cycle 1 smoke slice

**Manifest:** `experiments/benchmark_tasks/cycle1_manifest.json`

### Dry-run (verifier commands only — fixture baseline)

| | |
|---|---|
| run_id | ec65d75b-4478-4766-9ce2-bb29df61b035 |
| total | 3 |
| passed | 0 |
| failed | 3 |
| skipped | 0 |
| error | 0 |

### Full bounded run (CodePatchWorkflow — four-phase)

| | |
|---|---|
| run_id | 273397d8-c446-43cd-a379-ef5a3377fb1d |
| total | 3 |
| passed | 3 |
| failed | 0 |
| skipped | 0 |
| error | 0 |

---

## Interpretation

- Dry-run 0/3 correctly measures the unsolved fixture baseline — fixtures are in intentional "before" state.
- Full mode 3/3 confirms the bounded four-phase `code_patch` workflow (planner → writer → reviewer → verifier) applies edits correctly and passes verifier checks.
- Candidate is valid for bounded Cycle 1 benchmarking.
- This is not yet a general coding benchmark and does not include remote escalation.

---

## Claude Code bounded baseline — Benchmark Cycle 1

**Candidate tag:** milestone-1a-cycle1-bounded-candidate
**Candidate commit:** e8c28c7f6a3ddc4c7ff7fa41e8cfe12426068262

### Surface

| | |
|---|---|
| Surface | Claude Code |
| Model | Claude Sonnet 4.6 |
| Effort | low |
| Thinking | off if available |

### Comparison contract

- Same bounded Cycle 1 manifest slice
- Same fixture starting state
- Same verifier commands
- Same bounded edit payload semantics
- One fresh temp copy per task
- No manual repair prompts
- No file creation allowed
- No edits outside target file

### Task outcomes

| Task | Outcome |
|---|---|
| c1-001 | passed |
| c1-002 | passed |
| c1-003 | passed |

### Aggregate

| | |
|---|---|
| total | 3 |
| passed | 3 |
| failed | 0 |
| invalid | 0 |

### Interpretation

- Claude Code matches BackboneSDK on the bounded Cycle 1 smoke slice.
- This is a bounded-executor comparison only.
- It is not a natural-language coding comparison.

---

## Claude Code natural-language baseline — Benchmark Cycle 1

**Contract:** Natural-language (no caller-supplied edits)
**Surface:** Claude Code (CLI) — Claude Sonnet 4.6

Claude Code was given only the task description and allowed to inspect the fixture repo. No `bounded_context.edits` were supplied.

### Task outcomes

| Task | Outcome |
|---|---|
| c1-001 | passed |
| c1-002 | passed |
| c1-003 | passed |

### Aggregate

| | |
|---|---|
| total | 3 |
| passed | 3 |
| failed | 0 |

### Interpretation

- Claude Code achieved 3/3 on the natural-language smoke slice.
- This result is recorded separately from the bounded baseline and must not be aggregated with it.

---

## BackboneSDK natural-language smoke slice — Benchmark Cycle 1

**Contract:** Natural-language (no caller-supplied edits — planner and writer synthesise the fix)
**Manifest:** `experiments/benchmark_tasks/cycle1_nl/manifest.json`

### Aggregate

| | |
|---|---|
| run\_id | d641b4ff-7d7d-4875-a373-f5f75172749c |
| total | 3 |
| passed | 3 |
| failed | 0 |

### Task outcomes

| Task | Phases Run | Outcome |
|---|---|---|
| c1-001 | planner, writer, reviewer, verifier | passed |
| c1-002 | planner, writer, reviewer, verifier | passed |
| c1-003 | planner, writer, reviewer, verifier | passed |

### Interpretation

- BackboneSDK achieved 3/3 on the narrow natural-language smoke slice.
- All four phases executed end-to-end with no caller-supplied edits.
- This is a narrow, single-file, 3-task result. It is not evidence of general-purpose NL coding capability.
- NL results must not be aggregated with bounded results in any pass rate.
