# BackboneSDK — Codex Review Brief
## Post-1A Closure and Benchmark-Readiness Phase

## Role

You are the **high-thinking reviewer and local architect** for BackboneSDK immediately after Milestone 1A implementation.

The implementation agent reports Milestone 1A complete, docs aligned, and local verification passing. Your job is **not** to continue broad feature-building. Your job is to:

- verify milestone closure,
- reconcile any remaining doc/config mismatches,
- confirm benchmark readiness,
- freeze a benchmarkable candidate,
- and define the first benchmark protocol.

---

## Current stated repo status

Use the implementation handoff as the working starting point:

- documentation is said to align with repo state
- the documented local test command passed (`371 passed`)
- recommended first-run path is:
  - read `README.md`
  - read `docs/milestone-1a-plan.md`
  - run local pytest
  - run `backbonesdk check`
  - run `backbonesdk benchmark --dry-run`

### Current local model configuration to assume for this review

The user has decided to proceed with the following local Ollama models:

```bash
ollama pull qwen2.5-coder:7b
ollama pull qwen3.5:4b
ollama pull qwen3.5:9b
```

For the purposes of this review, assume the intended phase allocation is:

- **writer:** `qwen2.5-coder:7b`
- **planner:** `qwen3.5:9b`
- **reviewer:** `qwen3.5:9b`
- **verifier:** `qwen2.5-coder:7b` or repo-default verifier path if deterministic checks dominate
- **compactor/router:** `qwen3.5:4b`

Part of your review is to confirm whether this revised model allocation is:
- already supported by current config,
- requires only config/documentation updates,
- or requires a small implementation patch.

---

## Critical context

The Milestone 1A plan shows the implementation phases 0–13 marked complete, including the benchmark harness, tests, and documentation, but the **Model allocation plan** and **Definition of done** sections remained unchecked in the plan snapshot used during review. Your review must reconcile that mismatch before calling the repo fully benchmark-ready.

---

## Your objectives

### Objective 1 — Closure audit

Determine whether Milestone 1A is:

- **implementation-complete**,
- **benchmark-ready**, and
- **documentation-consistent**.

You should explicitly decide whether the previously unchecked “Model allocation plan” and “Definition of done” sections are:

- stale checklist artifacts that should now be updated,
- intentionally deferred,
- or evidence that a small closure patch is still needed.

### Objective 2 — Benchmark-readiness audit

Verify that the benchmark machinery is real and usable, not just scaffolded.

Confirm:

- benchmark task schema exists and is coherent
- benchmark CLI works
- dry-run path works
- results are logged
- summary reporting works
- the harness can support both:
  - small iterative internal slices
  - a later public benchmark target

### Objective 3 — Freeze recommendation

Recommend whether to:

- tag the current repo as `milestone-1a`,
- or make one small cleanup commit first.

If you recommend a cleanup commit, it must be:

- narrow,
- benchmark-readiness-focused,
- and not a new feature branch in disguise.

### Objective 4 — First benchmark protocol

Produce the first benchmark execution protocol:

- what to run first
- in what order
- what to log
- what baseline to compare against
- what counts as a valid first benchmark pass
- what failure taxonomy to use

---

## Review priorities

### Priority A — Truth alignment

The repo, docs, config, and CLI behavior should all agree.

Check:

- `README.md`
- `docs/milestone-1a-plan.md`
- `docs/benchmark-spec.md`
- `backbonesdk/core/config.py`
- CLI usage/help text
- provider connectivity assumptions

### Priority B — Minimal benchmarkability

Before touching any public benchmark, the system should be able to:

- run the local test suite cleanly
- connect to Ollama
- run `backbonesdk check`
- run `backbonesdk benchmark --dry-run`
- create a run record / result artifact
- produce a usable summary

### Priority C — No architecture drift

Do **not** broaden scope into:

- document extraction,
- fine-tuning,
- major model-routing redesign,
- UI/dashboard work,
- or multi-provider orchestration beyond what is necessary to benchmark the current Milestone 1A system.

### Priority D — Failure taxonomy over vanity score

The first benchmark cycle is for diagnosis, not marketing.

You should ensure the system captures reasons for failure such as:

- planner failure
- bad file selection
- patch incorrect
- verifier misconfiguration
- context loss
- over-editing
- under-editing
- escalation too early
- escalation too late
- harness/config error

---

## Required actions

### Phase 1 — Acceptance pass

Review the implementation against the Milestone 1A plan and handoff note.

**Deliverable:**
A short closure memo with:
- what is complete
- what is ambiguous
- what must be fixed before benchmark entry

### Phase 2 — Smoke benchmark validation

Run or specify the exact process to run:

- repo tests
- `backbonesdk check`
- `backbonesdk benchmark --dry-run`

**Deliverable:**
- smoke validation memo
- list of any failures or ambiguities

### Phase 3 — Candidate freeze

If smoke validation passes, specify:

- exact commit/tag to freeze
- exact model config to freeze
- exact benchmark config to freeze
- whether current default models are acceptable for the first benchmark cycle

**Deliverable:**
- benchmark candidate freeze recommendation

### Phase 4 — Baseline protocol

Define the baseline comparison against the current Claude Code / Sonnet path.

**Deliverable:**
- baseline run protocol
- comparison schema

### Phase 5 — First benchmark cycle plan

Define the first actual benchmark sequence:

1. smoke slice
2. internal dev slice
3. later public benchmark target

**Deliverable:**
- benchmark protocol document
- logging schema
- first comparison report template

---

## Explicit questions you must answer

1. Is Milestone 1A genuinely complete, or only implementation-complete?
2. Is the repo benchmark-ready today?
3. Should the revised local model defaults be accepted for the first benchmark cycle, or lightly revised first?
4. Should the repo be tagged now, or after one closure patch?
5. What exact command sequence should the user run next?
6. What exact artifacts/reports should be produced before any public benchmark claim?

---

## Constraints

- Prefer closure and benchmark readiness over new features.
- Keep any recommended code changes minimal.
- Do not redesign the full model stack yet.
- Do not start tuning or fine-tuning.
- Do not expand into the document workflow.
- Treat the first benchmark run as a **diagnostic cycle**, not a final score announcement.

---

## Deliverables expected from you

Please produce:

1. **Closure Audit Memo**
2. **Benchmark Readiness Memo**
3. **Freeze Recommendation**
4. **First Benchmark Execution Protocol**
5. **Open Issues List**
6. **Go / No-Go decision for benchmark entry**

---

## Recommended next action after your review

If the repo passes your closure + readiness review, the user should then do this:

1. install/pull the required Ollama models
2. run local tests
3. run `backbonesdk check`
4. run `backbonesdk benchmark --dry-run`
5. freeze the benchmark candidate
6. run the first small internal benchmark slice
7. compare against the Sonnet baseline
8. refine the system before any public benchmark run

---

## Practical command block for the user

Use this as the likely next local sequence unless your review identifies a blocking issue:

```bash
ollama pull qwen2.5-coder:7b
ollama pull qwen3.5:4b
ollama pull qwen3.5:9b

.venv/bin/python -m pytest tests/unit tests/integration tests/e2e
backbonesdk check
backbonesdk benchmark --dry-run
```

If the benchmark dry-run passes, your next job is to say whether the repo is ready to freeze for the first real benchmark slice.

---

## Strategic guardrail

Please keep asking:

- Is this necessary for benchmark readiness?
- Is this a closure fix or a new feature?
- Does this improve the reusable SDK, or only the current coding prototype?
- Are we overfitting to Claude Code rather than building BackboneSDK?

The output of this review should move the project into a **Benchmark Readiness + First Benchmark Cycle** phase, not back into open-ended implementation.
