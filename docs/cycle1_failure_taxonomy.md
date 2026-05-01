# BackboneSDK Benchmark Cycle 1 — Failure Taxonomy

**Scope:** Bounded smoke slice — 3 tasks, `code_patch` v0 contract
**Run ID (BackboneSDK full bounded):** 273397d8-c446-43cd-a379-ef5a3377fb1d
**Candidate tag:** milestone-1a-cycle1-bounded-candidate

---

## 1. Purpose of This Taxonomy

This document records the failure classification state for Benchmark Cycle 1 and provides a reusable taxonomy for classifying failures in future benchmark cycles.

Its purpose is dual:
- **Honest record** — capture what actually failed (or did not fail) in Cycle 1
- **Forward structure** — give future cycles a stable vocabulary for classifying failures by type, so patterns can be identified across runs without ad hoc labelling

This document should be updated in-place as new cycles produce real failures. It should not be rewritten from scratch — add entries under the relevant category and annotate with cycle and run ID.

---

## 2. Smoke-Slice Status Summary

| Benchmark | Result | Tasks |
|---|---|---|
| BackboneSDK full bounded | 3 / 3 passed | c1-001, c1-002, c1-003 |
| Claude Code bounded baseline | 3 / 3 passed | c1-001, c1-002, c1-003 |

**Dry-run baseline (fixture state check):**

| | |
|---|---|
| run\_id | ec65d75b-4478-4766-9ce2-bb29df61b035 |
| result | 0 / 3 passed (expected — fixtures in "before" state) |

The dry-run result is not a failure. It confirms that verifier commands are live and correctly measuring the unsolved fixture state.

---

## 3. No Task Failures Observed on the Bounded Smoke Slice

**As of Cycle 1, no task-level failures occurred.**

- c1-001: passed (BackboneSDK and Claude Code)
- c1-002: passed (BackboneSDK and Claude Code)
- c1-003: passed (BackboneSDK and Claude Code)

No harness errors, policy denials, or verifier command failures were recorded during either the BackboneSDK full bounded run or the Claude Code bounded baseline.

This means there are no failure entries to classify in this cycle. The taxonomy categories below are populated with `none` for this cycle and left as a template for future use.

---

## 4. Observed Non-Failure Limitations

The following are architectural scope constraints — not task failures. They reflect what was not tested in Cycle 1, not what broke.

| Limitation | Detail |
|---|---|
| Bounded contract required | Both systems required caller-supplied `bounded_context.edits`. No open-ended fix synthesis was tested. Tasks without `bounded_context` are skipped in full mode with an honest note, not counted as failures. |
| No natural-language synthesis | Neither system was given only the task description and asked to derive a patch. This is out of scope for Cycle 1. |
| No remote escalation exercised | BackboneSDK does not implement remote escalation in Milestone 1A. The `escalation_required` path exists in schema and runner but was not triggered by any Cycle 1 task. |
| 3-task slice only | The smoke slice is intentionally small. No coverage claims can be made about the wider task space. |
| Single environment | All results are from one machine (Apple M3 Pro, macOS 14.8.4, Ollama 0.20.2). Cross-environment variance is uncharacterised. |

These limitations should inform what is added to Cycle 2, not how Cycle 1 results are classified.

---

## 5. Reusable Failure Taxonomy Template

Use this taxonomy to classify failures in future cycles. Each failure entry should record: cycle, run\_id, task\_id, category, description, and resolution (if known).

---

### 5.1 Model-Related

Failures caused by the local model producing incorrect, malformed, or empty output.

**Examples:**
- Model returns empty diff / no edits
- Model produces syntactically invalid code
- Model refuses the instruction due to safety filter
- Model output exceeds context window mid-run

**Cycle 1 entries:** none

---

### 5.2 Routing-Related

Failures in phase dispatch, workflow selection, or phase-to-phase handoff.

**Examples:**
- Wrong workflow type invoked for a task
- Phase result not passed correctly to next phase
- Workflow exits early without reaching verifier phase

**Cycle 1 entries:** none

---

### 5.3 Memory-Related

Failures caused by incorrect, missing, or stale context passed between phases.

**Examples:**
- Planner output not accessible to writer
- Context window truncation causes writer to miss a constraint
- Previous phase artifact overwritten or lost

**Cycle 1 entries:** none

---

### 5.4 Verifier-Related

Failures caused by the verifier commands themselves, not the edit content.

**Examples:**
- `pytest` not importable in fixture environment
- Verifier command contains a shell metacharacter rejected by policy
- Test suite depends on a package not present in the fixture
- Verifier passes on a wrong result (false positive — test design issue)

**Cycle 1 entries:** none

---

### 5.5 Harness / Config-Related

Failures caused by the benchmark harness, runner configuration, or manifest errors.

**Examples:**
- `fixture_dir` not found (manifest points to missing directory)
- `manifest.json` fails schema validation
- `bounded_context` present but `edits` list is empty
- ShellTool policy denies a valid verifier command
- Log path misconfigured (logs written to tracked fixture dir)

**Cycle 1 entries:** none

---

### 5.6 Bounded-Contract / Setup-Related

Failures caused by incorrect or incomplete `bounded_context` payload in the manifest.

**Examples:**
- `edits` list contains a path that does not exist in the fixture
- `target_files` does not match the file modified by `edits`
- Edit content is syntactically broken before the workflow runs
- Task missing `bounded_context` in full mode (skipped, not failed — but may indicate manifest authoring error)

**Cycle 1 entries:** none

---

### 5.7 Over-Editing / Unauthorized File Changes

Failures caused by the executor modifying files outside the declared `target_files`.

**Examples:**
- Writer phase edits a file not listed in `target_files`
- Writer creates a new file not authorised by the task
- Reviewer phase modifies fixture content directly

**Cycle 1 entries:** none

---

### 5.8 Under-Editing / Incomplete Patch Application

Failures caused by the executor applying an incomplete or partial edit that leaves the verifier failing.

**Examples:**
- Only part of the required change is applied (e.g., function body fixed but import not added)
- Edit applied to wrong line range due to offset error
- Writer skips a file in the `edits` list silently

**Cycle 1 entries:** none

---

## 6. Guidance: Classifying Future Failures

When a task failure occurs in a future cycle, follow this process:

1. **Check the verifier output first.** If verifier commands pass, the task is not a failure regardless of what happened in earlier phases. If verifier commands fail, the task is a failure.

2. **Identify the proximate cause.** Which phase or component produced the bad output? Use the run's `results/<task_id>.json` (outcome, phases\_run, verifier\_checks, notes) and `logs/<task_id>_commands.jsonl` as evidence.

3. **Assign a primary category** from section 5. A failure may touch multiple categories — record the primary cause only unless a secondary cause is independently significant.

4. **Record with full traceability:** cycle label, run\_id, task\_id, category, one-line description, and the evidence file path.

5. **Do not conflate limitations with failures.** A task skipped due to missing `bounded_context` is a setup issue (5.6), not a model failure. A verifier command denied by policy is a harness issue (5.5), not a model failure.

6. **Escalation outcomes are not failures by default.** If `escalation_required=True` is returned by the reviewer, record the outcome as `escalated` (not `failed`) and note whether escalation was expected for this task type.

---

*This document covers Benchmark Cycle 1 only. Extend in place for Cycle 2 and beyond.*
