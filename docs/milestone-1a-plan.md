# BackboneSDK — Milestone 1A Claude Code Execution Plan

## Purpose

This document is the **strict execution plan** for implementing **Milestone 1A** of BackboneSDK:

> Build a local-first `code_patch` workflow that can replace a meaningful subset of Claude Code tasks on a real repository, using Ollama-hosted local models by default and escalating only when needed.

This plan is written for a **strict-executor Claude Code agent**. The agent should complete tasks in order, update checkboxes, keep changes minimal, and avoid speculative redesigns.

---

## Recommended Claude Code operating mode

### Default mode
- **Model:** Claude Sonnet 4.6
- **Thinking:** **OFF**
- **Effort:** **low**

### Why this is the default
This plan is intentionally explicit and phase-based. The agent is not being asked to invent the architecture; it is being asked to **execute** it. Because thinking is enabled by default in Claude Code and adaptive reasoning spends tokens according to effort, leaving thinking on would add unnecessary token spend for routine checklist execution. Claude Code allows thinking to be disabled for the session, and effort can be set to `low`, `medium`, or `high` on Sonnet 4.6. Anthropic also notes that higher effort is mainly useful for harder architectural, debugging, and tradeoff-heavy tasks. citeturn666551view0turn666551view1turn539355search3

### Temporary escalation mode
Use **Thinking ON + Effort medium** only for one of these cases:
- the agent must resolve a blocking architectural contradiction not covered by this plan
- the verifier fails twice and the failure cause is unclear
- the task requires a repo-wide planning decision across many files
- the agent must reconcile conflicting implementation paths before proceeding

After the blocking step is resolved, return to **Thinking OFF + Effort low**.

### Session commands
Recommended session setup:
```bash
/effort low
```
Then disable thinking for the session if it is on:
- macOS: `Option+T`
- Windows/Linux: `Alt+T`

Claude Code documents that thinking is enabled by default, effort can be set with `/effort`, and thinking can be toggled for the current session with `Option+T` / `Alt+T`. citeturn666551view0

---

## Token-efficiency guidance

## Important rule
Do **not** place this full document in `CLAUDE.md`.

Claude Code automatically includes `CLAUDE.md` files from the working directory and parent directories when relevant, so a very large `CLAUDE.md` will keep inflating context usage. Anthropic’s docs also recommend keeping detailed supporting material in separate files so it does not load every time. citeturn666551view0turn666551view2

### Recommended document layout
Use this structure:
```text
CLAUDE.md                          # short executor instructions only
/docs/milestone-1a-plan.md         # this full checklist document
/docs/architecture-notes.md        # optional supporting notes
/docs/benchmark-spec.md            # optional benchmark details
```

### Minimal `CLAUDE.md`
Create a small `CLAUDE.md` that says, in effect:
- this repo follows the Milestone 1A execution plan in `/docs/milestone-1a-plan.md`
- execute one phase at a time
- update checkboxes in the plan as tasks complete
- do not redesign the plan without recording the reason
- do not read the whole repository when only the current phase files are needed

Keep `CLAUDE.md` under ~30 lines.

---

## Strict executor rules

The Claude Code agent must follow these rules throughout the implementation:

- [ ] Read this plan before starting work.
- [ ] Work **phase by phase** in order.
- [ ] Do not skip unchecked prerequisite tasks.
- [ ] Before editing code, identify the exact files required for the current task.
- [ ] Keep changes minimal and local to the current milestone.
- [ ] Update checkboxes in this document as tasks are completed.
- [ ] Record any deviation from the plan in the **Deviation Log** section.
- [ ] If blocked for more than two attempts, switch temporarily to **Thinking ON + Effort medium**, resolve the blocker, document the resolution, then switch back.
- [ ] Do not add optional features unless this plan explicitly marks them in-scope.
- [ ] Do not fine-tune models, build a UI, or add multi-tenant SaaS concerns in Milestone 1A.
- [ ] Prefer deterministic validation over model judgment whenever possible.
- [ ] Prefer Python implementation over introducing additional runtimes.

---

## Milestone 1A deliverables

By the end of Milestone 1A, the repository should contain:

- [ ] A Python package for BackboneSDK.
- [ ] A provider abstraction with a working Ollama provider.
- [ ] Typed artifacts for task, plan, work, review, verification, and run logging.
- [ ] A `code_patch` workflow with planner, writer, reviewer, and verifier phases.
- [ ] Tool wrappers for file operations, search, git inspection, and approved shell commands.
- [ ] A policy layer for allowed / denied shell commands.
- [ ] A basic memory layer with compaction and artifact storage.
- [ ] A telemetry layer that records route, phase outcomes, and escalation reasons.
- [ ] A benchmark harness with an initial real-task dataset.
- [ ] A CLI for running workflow tasks and benchmark jobs.
- [ ] A slim `CLAUDE.md` and this plan stored in `/docs/`.

---

## Out of scope for Milestone 1A

- [ ] Document extraction workflow implementation.
- [ ] Fine-tuning or LoRA training.
- [ ] UI or dashboard frontend.
- [ ] VS Code extension.
- [ ] Multi-tenant auth / billing.
- [ ] Container sandboxing beyond basic policy controls.
- [ ] Large-scale multi-agent swarms.
- [ ] Production-grade remote deployment.

These items may be documented, but they must **not** be implemented during Milestone 1A.

---

## Target repository structure

Create and maintain this structure:

```text
backbonesdk/
  pyproject.toml
  README.md
  CLAUDE.md
  docs/
    milestone-1a-plan.md
    architecture-notes.md
    benchmark-spec.md

  backbonesdk/
    __init__.py

    api/
      app.py
      routes_runs.py
      routes_workflows.py

    cli/
      main.py

    core/
      config.py
      enums.py

      providers/
        base.py
        ollama.py
        openai_compat.py
        anthropic_compat.py

      routing/
        base.py
        rules.py
        model_router.py

      memory/
        base.py
        session_store.py
        compactor.py
        artifact_index.py
        repo_map.py

      workflows/
        base.py
        code_patch.py

      tools/
        base.py
        file_tools.py
        shell_tools.py
        git_tools.py
        search_tools.py

      validators/
        base.py
        code_checks.py
        artifact_checks.py
        policy_checks.py

      artifacts/
        task.py
        plan.py
        work.py
        review.py
        verification.py
        run_record.py

      telemetry/
        logger.py
        events.py
        store.py

    tests/
      unit/
      integration/
      e2e/

    experiments/
      benchmark_tasks/
      configs/
      reports/
```

---

## Phase 0 — Repository bootstrap

### Goal
Create the initial project structure, packaging, baseline docs, and execution scaffolding.

### Tasks
- [x] Create the repository root structure shown above.
- [x] Add `pyproject.toml`.
- [x] Choose dependency manager (`uv` or `poetry`) and record the decision in `README.md`.
- [x] Create package init files.
- [x] Create a minimal `README.md` with project purpose and quick-start placeholder.
- [x] Create a minimal `CLAUDE.md` with strict executor instructions and a pointer to `/docs/milestone-1a-plan.md`.
- [x] Copy this execution plan into `/docs/milestone-1a-plan.md`.
- [x] Create empty module files for all planned package paths.
- [x] Add a basic test runner configuration.
- [x] Add linting / formatting config if needed.

### Acceptance criteria
- [x] Repo installs locally.
- [x] Python package imports without error.
- [x] Test command runs successfully, even if only placeholder tests exist.
- [x] `CLAUDE.md` remains concise.

### Notes to executor
Do not over-engineer bootstrap. The target is a clean skeleton, not feature completeness.

---

## Phase 1 — Artifact schemas

### Goal
Define the typed artifacts that all phases will pass between one another.

### Required artifacts
Implement Pydantic models for:
- [x] `TaskRequest`
- [x] `PlanArtifact`
- [x] `WorkArtifact`
- [x] `ReviewArtifact`
- [x] `VerificationArtifact`
- [x] `RunRecord`
- [x] Supporting enums and shared base classes

### Required fields
#### `TaskRequest`
- [x] `task_id`
- [x] `workflow`
- [x] `repo_path`
- [x] `user_goal`
- [x] `constraints`
- [x] `context`

#### `PlanArtifact`
- [x] `task_id`
- [x] `phase`
- [x] `summary`
- [x] `target_files`
- [x] `steps`
- [x] `risks`
- [x] `confidence`

#### `WorkArtifact`
- [x] `task_id`
- [x] `phase`
- [x] `edits`
- [x] `commands_run`
- [x] `open_issues`
- [x] `self_assessed_confidence`

#### `ReviewArtifact`
- [x] `task_id`
- [x] `phase`
- [x] `issues_found`
- [x] `required_followups`
- [x] `approval`

#### `VerificationArtifact`
- [x] `task_id`
- [x] `phase`
- [x] `checks`
- [x] `final_status`
- [x] `escalation_required`

#### `RunRecord`
- [x] `run_id`
- [x] `task_id`
- [x] `workflow`
- [x] `route`
- [x] `timing`
- [x] `result`

### Acceptance criteria
- [x] All artifact schemas validate example payloads.
- [x] Invalid payloads fail clearly.
- [x] Shared types avoid duplication.

### Notes to executor
This phase is foundational. Do not proceed to workflow implementation until the artifact contract is stable.

---

## Phase 2 — Provider layer

### Goal
Create a provider abstraction and implement Ollama first.

### Tasks
- [x] Create `ModelProvider` base interface.
- [x] Define request / response structures for plain and structured generation.
- [x] Implement `OllamaProvider`.
- [x] Stub `OpenAICompatibleProvider`.
- [x] Stub `AnthropicCompatibleProvider`.
- [x] Add config support for model names and endpoints.
- [x] Add health-check logic for Ollama availability.
- [x] Add a small provider smoke test.

### Required capabilities
- [x] `generate()`
- [x] `generate_structured()`
- [x] capability checks such as schema/tool support

### Acceptance criteria
- [x] Local generation works against Ollama.
- [x] Structured generation returns data that validates against a schema.
- [x] Provider errors are surfaced cleanly.

### Notes to executor
Do not build every provider fully. Only Ollama needs to be functional in Milestone 1A.

---

## Phase 3 — CLI and service entrypoints

### Goal
Create basic ways to run the SDK without relying on an external UI.

### Tasks
- [x] Implement a CLI entrypoint in `backbonesdk/cli/main.py`.
- [x] Add command to run a single `code_patch` task.
- [x] Add command to run a benchmark suite.
- [x] Add command to validate config / provider connectivity.
- [x] Create FastAPI app skeleton.
- [x] Add placeholder routes for runs and workflows.

### Acceptance criteria
- [x] CLI can submit a test task.
- [x] API app starts locally.
- [x] Entry points are documented in `README.md`.

### Notes to executor
Keep this thin. The CLI and API are just control surfaces for the workflow engine.

---

## Phase 4 — Tool layer and safety policy

### Goal
Create controlled tool wrappers for the `code_patch` workflow.

### Tools to implement
- [x] File read tool
- [x] File write tool
- [x] Directory list / glob tool
- [x] Text search / grep tool
- [x] Git diff tool
- [x] Git status tool
- [x] Approved shell execution tool

### Policy work
- [x] Create command allow / ask / deny configuration.
- [x] Default-deny dangerous commands.
- [x] Restrict shell execution to repo-scoped working directory.
- [x] Log all executed shell commands.
- [x] Add policy checks before shell execution.

### Suggested allowed commands for Milestone 1A
- [x] `pytest *`
- [x] `python -m pytest *`
- [x] `ruff check *`
- [x] `mypy *`
- [x] `git diff *`
- [x] `git status *`

### Suggested denied commands for Milestone 1A
- [x] `rm *`
- [x] `curl *`
- [x] `wget *`
- [x] `pip install *`
- [x] `poetry add *`
- [x] `docker *`

### Acceptance criteria
- [x] Tool wrappers work independently in tests.
- [x] Shell policy blocks denied commands.
- [x] Command logs are persisted.

### Notes to executor
Prefer explicit wrappers over generic execution primitives.

---

## Phase 5 — Routing layer

### Goal
Create the first rule-based router.

### Tasks
- [x] Define routing interfaces.
- [x] Implement `choose_workflow()`.
- [x] Implement `choose_model()`.
- [x] Implement rule-first routing logic.
- [x] Add optional model-assisted routing hook for later use.
- [x] Add tests covering route decisions.

### Routing rules v0
- [x] If task requires repo edits and verification, route to `code_patch`.
- [x] If context estimate exceeds budget, compact before the next phase.
- [x] Use small model for compaction / lightweight summary work.
- [x] Use coding-specialist model for writer phase.
- [x] Escalate after repeated verifier failures or low planner confidence.

### Acceptance criteria
- [x] Router decisions are deterministic under test.
- [x] Route explanations are recorded in `RunRecord`.

### Notes to executor
Do not build an LLM-only router yet.

---

## Phase 6 — Workflow engine base

### Goal
Define the generic workflow contract and phase runner.

### Tasks
- [x] Create base workflow interface.
- [x] Create phase runner abstraction.
- [x] Add support for phase-local context.
- [x] Add support for artifact passing between phases.
- [x] Add per-phase timing and error recording.
- [x] Add failure handling and retry limits.

### Acceptance criteria
- [x] A workflow can run phases in sequence.
- [x] Each phase consumes and emits typed artifacts.
- [x] Failures are recorded cleanly.

### Notes to executor
The workflow engine must be generic enough for later reuse by `document_extract`, but only `code_patch` is implemented now.

---

## Phase 7 — `code_patch` workflow implementation

### Goal
Implement planner, writer, reviewer, and verifier phases.

### Planner tasks
- [x] Read `TaskRequest`.
- [x] Inspect repo map and supplied entry files.
- [x] Select likely target files.
- [x] Produce a minimal execution plan.
- [x] Estimate confidence.

### Writer tasks
- [x] Read `PlanArtifact`.
- [x] Open only the necessary files.
- [x] Make minimal edits.
- [x] Record commands run.
- [x] Record open issues.

### Reviewer tasks
- [x] Compare work to task and plan.
- [x] Flag missing edge cases.
- [x] Flag likely overreach.
- [x] Approve, reject, or approve conditionally.

### Verifier tasks
- [x] Run deterministic checks.
- [x] Execute targeted tests first.
- [x] Run broader checks only when needed.
- [x] Return pass/fail with explicit check list.

### Acceptance criteria
- [x] Workflow can complete a simple bugfix task end-to-end.
- [x] The verifier produces a machine-readable result.
- [x] Reviewer does not mutate code directly.
- [x] Writer does not become an unconstrained replanning agent.

### Notes to executor
Keep the reviewer and verifier separate. The reviewer reasons; the verifier checks.

---

## Phase 8 — Memory layer v0

### Goal
Implement structured memory and context compaction.

### Components
- [x] Session store
- [x] Artifact index
- [x] Repo map
- [x] Compactor

### Repo map tasks
- [x] Build a lightweight summary of repository structure.
- [x] Store file-level summaries or metadata.
- [x] Avoid reading full file contents unless needed.

### Compactor tasks
- [x] Compact phase history into structured facts.
- [x] Store decisions taken.
- [x] Store unresolved issues.
- [x] Store artifacts needed for retrieval in the next phase.

### Trigger rules
- [x] Compact at phase boundaries.
- [x] Compact when prompt budget crosses threshold.
- [x] Compact after heavy tool-output accumulation.

### Acceptance criteria
- [x] Long tasks do not require replaying full conversation history.
- [x] Next phases can proceed from compacted state.

### Notes to executor
Compaction output should be structured data, not a large prose summary.

---

## Phase 9 — Telemetry and run logging

### Goal
Make every run auditable and replayable.

### Tasks
- [x] Create telemetry event schema.
- [x] Create SQLite-backed telemetry store.
- [x] Record phase timings.
- [x] Record route decisions.
- [x] Record model choice per phase.
- [x] Record verifier results.
- [x] Record escalation triggers.
- [x] Record human intervention flag.

### Acceptance criteria
- [x] A completed run can be inspected after execution.
- [x] Route / timing / result data is queryable.

### Notes to executor
Do not build a dashboard yet. Storage and retrieval are enough.

---

## Phase 10 — Escalation path

### Goal
Add controlled fallback behavior when local execution is insufficient.

### Escalation triggers
- [x] Planner confidence below threshold
- [x] Two failed verifier cycles
- [x] Context still too large after compaction
- [x] Workflow hits architecture-level ambiguity
- [x] Policy denies a required action and no safe local alternative exists

### Tasks
- [x] Define escalation result type.
- [x] Add escalation decision function.
- [x] Add placeholder remote provider config path.
- [x] Record why escalation happened.
- [x] Ensure escalation never happens silently.

### Acceptance criteria
- [x] Runs either succeed locally or surface a clear escalation outcome.
- [x] Escalation reasons are queryable.

### Notes to executor
The fallback provider may be stubbed for Milestone 1A if needed, but the decision path must exist.

---

## Phase 11 — Benchmark harness

### Goal
Create a real evaluation loop.

### Tasks
- [x] Define benchmark task schema.
- [x] Create `experiments/benchmark_tasks/` structure.
- [x] Add at least 10–15 real initial tasks.
- [x] Add benchmark runner CLI.
- [x] Add result comparison output.
- [x] Add summary report generation.

### Initial task buckets
- [x] failing test bugfix
- [x] small feature addition
- [x] contained refactor
- [x] test generation
- [x] lint / type remediation
- [x] repo understanding summary

### Acceptance criteria
- [x] Benchmarks run repeatably.
- [x] Results are stored with run metadata.
- [x] Initial benchmark report can be generated.

### Notes to executor
Use real tasks from actual repositories wherever possible.

---

## Phase 12 — Tests and quality gates

### Goal
Add enough automated checks that the SDK itself can be trusted.

### Tasks
- [x] Unit tests for artifact schemas
- [x] Unit tests for provider layer
- [x] Unit tests for routing rules
- [x] Unit tests for policy checks
- [x] Integration tests for workflow phase sequencing
- [x] End-to-end smoke test for a simple `code_patch` run

### Acceptance criteria
- [x] CI-equivalent local test suite passes.
- [x] No core module is entirely untested.

### Notes to executor
Focus on stability over perfect coverage.

---

## Phase 13 — Documentation and handoff

### Goal
Leave the repo understandable for later review by a high-effort Codex agent.

### Tasks
- [x] Update `README.md` with setup and run instructions.
- [x] Document configuration for Ollama.
- [x] Document recommended local models.
- [x] Document workflow artifacts.
- [x] Document benchmark format.
- [x] Document known limitations.
- [x] Produce a short end-of-milestone summary.

### Acceptance criteria
- [x] Another agent can run the project from docs.
- [x] Milestone 1A scope and limits are obvious from the docs.

---

## Model allocation plan for Milestone 1A

### Default roles
- [x] **Router / compactor:** Qwen3.5 4B class
- [x] **Writer / main coding agent:** Qwen2.5-Coder 7B class
- [ ] **Optional adjudicator / fallback reviewer:** GPT-OSS 20B class

### Implementation requirements
- [x] Model names must be configurable.
- [x] The workflow must not hardcode one specific provider-only model string.
- [x] The routing layer must record which model was chosen and why.

---

## Definition of done for Milestone 1A

Milestone 1A is complete only when all of the following are true:

- [x] The project boots locally.
- [x] Ollama-backed generation works.
- [x] The `code_patch` workflow runs end-to-end.
- [x] Planner, writer, reviewer, and verifier phases are implemented.
- [x] The verifier executes deterministic checks.
- [x] Context compaction works at phase boundaries.
- [x] Telemetry is stored.
- [x] Escalation exists and is explicit.
- [x] An initial benchmark suite runs.
- [x] The repository docs are sufficient for external review.

---

## Recommended execution order

The agent should complete phases in this exact order:

- [x] Phase 0 — Repository bootstrap
- [x] Phase 1 — Artifact schemas
- [x] Phase 2 — Provider layer
- [x] Phase 3 — CLI and service entrypoints
- [x] Phase 4 — Tool layer and safety policy
- [x] Phase 5 — Routing layer
- [x] Phase 6 — Workflow engine base
- [x] Phase 7 — `code_patch` workflow
- [x] Phase 8 — Memory layer v0
- [x] Phase 9 — Telemetry and run logging
- [x] Phase 10 — Escalation path
- [x] Phase 11 — Benchmark harness
- [x] Phase 12 — Tests and quality gates
- [x] Phase 13 — Documentation and handoff

Do not reorder without documenting the reason.

---

## Deviation Log

Use this section only if the implementation must diverge from the plan.

### Template
```md
- Date:
- Phase:
- Planned task:
- Actual change:
- Reason:
- Impact:
- Follow-up needed:
```

### Entries

- Date: 2026-04-05
- Phase: 1 (Phase 1 review fix)
- Planned task: "Supporting enums and shared base classes" — checked prematurely; `BaseArtifact` was not implemented in the first pass.
- Actual change: Added `PhaseLabel` enum to `core/enums.py`; introduced `BaseArtifact` (with `task_id`, `phase: PhaseLabel`) and `Confidence` annotated type in `core/artifacts/base.py`; all four phase artifacts now subclass `BaseArtifact`.
- Reason: Phase 1 review identified that `phase` was a free-form `str` and confidence validation was inconsistent. `BaseArtifact` was the minimal shared mechanism needed to fix both without duplication.
- Impact: Cleaner artifact contract; no downstream breakage (Phase 2+ not yet implemented).
- Follow-up needed: None.

- Date: 2026-04-05
- Phase: 2 (Phase 2 review fix)
- Planned task: "capability checks such as schema/tool support" — initial implementation used an abstract `supports_structured` boolean property that raised `NotImplementedError` on stubs.
- Actual change: Replaced abstract `supports_structured` property with `ProviderCapabilities` frozen dataclass and a concrete `capabilities()` method on `ModelProvider` returning `ProviderCapabilities()` by default. `OllamaProvider` overrides to return `ProviderCapabilities(supports_structured=True)`. Stubs inherit the default safely.
- Reason: Phase 2 review identified that capability inspection must not raise on stub providers; a shared capability object is also more extensible than ad hoc booleans.
- Impact: Callers use `provider.capabilities().supports_structured` instead of `provider.supports_structured`. Minimal; Phase 3+ not yet implemented.
- Follow-up needed: None.

- Date: 2026-04-06
- Phase: 3 (Phase 3 review fix)
- Planned task: CLI/API task submission surfaces; the initial implementation drifted from `TaskRequest` field names and added fields not in the contract.
- Actual change: CLI `run` renamed `--goal` → `--user-goal`; removed `--model` from `run`; `--model` in `check` now calls `OllamaProvider.model_available()` for a bounded real check. API `CodePatchRequest` replaced with `CodePatchTaskRequest(TaskRequest)` — subclasses `TaskRequest` directly, defaults `workflow=code_patch`, sets `extra="forbid"` so unknown fields return 422.
- Reason: Phase 3 review identified three-way shape drift between `TaskRequest`, the CLI, and the API; the `check --model` flag was misleading; unknown fields were silently dropped.
- Impact: Public CLI option is `--user-goal`; API body is `TaskRequest`-shaped. `model_available()` added to `OllamaProvider` (minimal Phase 2 addition, no interface change).
- Follow-up needed: None.

- Date: 2026-04-06
- Phase: 4 (Phase 4 review fix)
- Planned task: Shell execution safety and file operation scoping.
- Actual change: (1) `ShellTool` rejects shell metacharacters (`;`, `&&`, `||`, `|`, `>`, `<`, `` ` ``, `$(`, `\n`) before policy evaluation; runs with `shell=False` using shlex-parsed argv — shell is never invoked. (2) `read_file`, `write_file`, `list_directory`, `grep_files` each require a `repo_root` parameter and call `_assert_within_root()` before operating. (3) Default log path computed as `repo_root / "logs" / "shell_commands.jsonl"` — no longer relative to process cwd.
- Reason: Phase 4 review identified that `shell=True` + fnmatch allowed chaining injection; file tools had no path boundary; default log was process-cwd-relative.
- Impact: Breaking signature change on all four file/search functions (added required `repo_root` param); all callers and tests updated. Shell metachar set is explicit and documentable.
- Follow-up needed: None.

- Date: 2026-04-06
- Phase: 5 (Phase 5 review fix)
- Planned task: "optional model-assisted routing hook" — initial implementation allowed the hook to weaken deterministic safety decisions (disable compaction, disable escalation, replace workflow).
- Actual change: `ModelRouter._enforce_safety()` re-applies rule-derived `compact`, `escalate`, and `workflow` values after the hook runs, clamping any attempt to weaken them. Hook may still override `model`. Clamping is recorded in `reasons`.
- Reason: Phase 5 review identified the hook could silently remove safety constraints set by deterministic rules.
- Impact: Hook influence is now bounded to non-safety metadata (model name). No interface changes.
- Follow-up needed: None.

---

## Optional spike — Pattern Memory v0

This is **not required** for Milestone 1A completion, but may be explored only after all core tasks are done.

### Purpose
Store recurring task patterns, fix archetypes, and failure signatures so smaller models can retrieve reusable structures instead of re-deriving them from scratch.

### Strict limit
If this spike is attempted:
- [ ] It must remain isolated behind a small interface.
- [ ] It must not block Milestone 1A completion.
- [ ] It must not trigger repo-wide refactoring.

### Possible deliverables
- [ ] Pattern schema
- [ ] Lightweight retrieval path for planner/reviewer
- [ ] One or two example patterns

If the spike threatens schedule or simplicity, bench it immediately.

---

## Executor summary

If you are Claude Code executing this plan:

1. Work in **Thinking OFF + Effort low** by default.
2. Keep `CLAUDE.md` short and keep this plan in `/docs/`.
3. Execute one phase at a time.
4. Update checkboxes as you complete tasks.
5. Use temporary **Thinking ON + Effort medium** only to resolve real blockers.
6. Keep the implementation minimal, typed, auditable, and deterministic.
7. Leave the repository ready for review by a high-effort Codex agent.
