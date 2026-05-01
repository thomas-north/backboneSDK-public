# BackboneSDK

BackboneSDK is a **local-first orchestration SDK** for building AI workflows that let **small and mid-sized open models punch above their raw weight**.

It is designed to help teams move from:

- **remote-LLM-first workflows**
- to **local-first, provider-agnostic, benchmarked workflows**

by combining:

- routed local models
- typed workflow artifacts
- deterministic validation
- structured memory and compaction
- hierarchical decomposition
- selective escalation only when necessary

The goal is not just to *replace* a remote LLM backbone. The goal is to build a system layer that can make local models **competitive from a laptop** through architecture, not just raw parameter count.

---

## Product thesis

BackboneSDK is built on a simple idea:

> **A strong orchestration system can make smaller local models perform above their apparent weight.**

That means BackboneSDK is not trying to be:
- one giant local model
- one autonomous agent
- one benchmark trick
- one coding-only product

Instead, it is trying to become a reusable orchestration substrate that improves local model performance through:

- **routing** — send each task or phase to the smallest capable model
- **Pattern Memory** — retrieve recurring motifs, failure signatures, and solution archetypes
- **hierarchical decomposition** — use a stronger local model to break hard work into smaller, solvable subtasks
- **typed workflow artifacts** — keep state explicit and inspectable
- **deterministic validators** — ground outputs with tests, rules, and schema checks
- **selective escalation** — only use stronger external models for the hard tail

---

## What BackboneSDK is

BackboneSDK is a **general local-first orchestration SDK** intended to replace remote LLM backbones across multiple workflow types through routing, memory, validators, and selective escalation.

It should be understood in three layers:

### 1. Core SDK
Reusable orchestration primitives:
- provider abstraction
- workflow engine
- routing
- artifact schemas
- memory / compaction
- validation framework
- telemetry
- escalation interface

### 2. Workflow packs
Domain-specific implementations built on top of the core SDK.

Examples:
- `code_patch`
- `document_extract`
- `cv_match`

### 3. Evaluation layer
Benchmark and reporting infrastructure used to measure workflows honestly.

Examples:
- internal benchmark slices
- comparison reports
- official benchmark bridges
- failure taxonomy reports

The evaluation layer should **measure** the architecture, not define it.

---

## What makes BackboneSDK different

BackboneSDK is not only a “local replacement” story.

Its real edge, if successful, is **architectural amplification**.

### Pattern Memory
BackboneSDK aims to let smaller models reason more like strong domain practitioners: not by re-deriving everything from scratch, but by recognizing recurring structures.

Pattern Memory is the idea that the system can store and retrieve:
- recurring task motifs
- common failure signatures
- solution archetypes
- workflow-specific decomposition templates
- repo-specific or domain-specific repair patterns

This is the cleaner product version of the earlier “chess-player thinking” idea.

### Hierarchical decomposition
BackboneSDK also aims to support a pattern where a stronger local model decomposes a hard task into smaller bounded tasks that weaker, cheaper local workers can solve.

A likely example:
- a larger local model such as `gemma4:26b` or a higher-capacity Qwen 3.5 variant plans or decomposes
- smaller local models execute the subtasks
- deterministic validators and reviewers ground the result

This is one of the main ways BackboneSDK could make laptop-hosted systems more competitive than raw parameter counts alone suggest.

---

## Current focus

The current proving workflow is **`code_patch`**.

This workflow exists to prove that the core orchestration substrate can:
- plan work in phases
- pass state through typed artifacts
- route work across local models
- validate results deterministically
- benchmark performance honestly
- improve through measured refinement

The current coding track is not the whole product. It is the **first proving pack**.

The next major proving workflow is expected to be **`document_extract`**, which is important because it will test whether the architecture really generalizes beyond coding.

---

## Current project stage

BackboneSDK is currently:
- implementation-complete through the first coding milestone
- in the internal benchmark and refinement stage for the coding workflow
- evolving toward a stronger product thesis centered on **local model amplification**, not only substitution

This means the repo should currently be understood as:

> **a benchmarkable local-first orchestration SDK with one active proving workflow (`code_patch`) and a broader multi-workflow vision**

---

## Model direction

The project should now be thought of primarily in terms of **Qwen 3.5** and **Gemma 4** families.

### Current installed local models
- `gemma4:e2b`
- `gemma4:e4b`
- `qwen3.5:9b`
- `qwen3.5:4b`

### Expected coding workflow additions
If needed for the active coding benchmark cycle, install:
- `qwen2.5-coder:7b`

### Current strategic direction
- **Qwen 3.5 family** is the main candidate family for routing, reasoning, and coding-oriented orchestration experiments
- **Gemma 4 family** is the main candidate family for multimodal work, decomposition, and later document workflows
- model choice should remain **benchmark-driven**
- the architecture should remain **provider- and model-family-flexible**

BackboneSDK should not be defined by any one model family. But the product story should clearly reflect that current experimentation is moving toward **Qwen 3.5 + Gemma 4** as the most interesting local-first foundation.

---

## Setup

This project uses **uv**.

Install dependencies:

```bash
pip install uv
uv sync
```

If the repository already has `.venv/`, you can use it directly:

```bash
.venv/bin/python --version
```

---

## Local verification

Run the local test suite from the repo root:

```bash
.venv/bin/python -m pytest tests/unit tests/integration tests/e2e
```

Recommended lint check:

```bash
.venv/bin/python -m ruff check .
```

---

## Ollama setup

BackboneSDK expects a reachable Ollama server.

Default local endpoint:

```text
http://localhost:11434
```

Useful commands:

```bash
# Pull active local models
ollama pull qwen3.5:4b
ollama pull qwen3.5:9b
ollama pull gemma4:e2b
ollama pull gemma4:e4b

# Optional coding-writer baseline if needed
ollama pull qwen2.5-coder:7b

# List installed models
ollama ls

# Check provider connectivity from BackboneSDK
backbonesdk check
backbonesdk check --base-url http://localhost:11434
```

Dry-run benchmark mode does **not** require live model execution. Live workflow runs and real benchmark passes do.

---

## CLI entry points

```bash
# Check provider connectivity
backbonesdk check
backbonesdk check --base-url http://localhost:11434

# Submit a code_patch task
backbonesdk run --task-id t-001 --repo-path /path/to/repo --user-goal "Fix the failing test"

# Run benchmark harness
backbonesdk benchmark
backbonesdk benchmark --suite-path experiments/benchmark_tasks
backbonesdk benchmark --dry-run
```

---

## Workflow artifacts

BackboneSDK uses typed artifacts to pass state between workflow phases:

- `TaskRequest`
- `PlanArtifact`
- `WorkArtifact`
- `ReviewArtifact`
- `VerificationArtifact`
- `RunRecord`

For the current `code_patch` workflow, the phase order is:

1. planner
2. writer
3. reviewer
4. verifier

Routing, compaction, telemetry, retry, and escalation logic wrap around that flow.

---

## Benchmarks and evaluation

BackboneSDK is built around **measured system performance**, not anecdotal agent behavior.

Benchmark tasks live under:

```text
experiments/benchmark_tasks/
```

Typical benchmark output location:

```text
experiments/reports/<run_id>/summary.json
experiments/reports/<run_id>/summary.md
```

Current benchmark philosophy:

- benchmark the **system**, not just the model
- prefer internal diagnostic slices before broader public claims
- use deterministic verification wherever possible
- classify failures honestly
- improve routing, decomposition, memory, and validation before reaching for tuning
- use benchmarks as a tool for refinement, not as the product definition

---

## API entry points

Start the API server:

```bash
uv run uvicorn backbonesdk.api.app:app --reload
```

Expected endpoints include:

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/runs` | List recorded runs |
| GET | `/runs/{run_id}` | Get a run by ID |
| GET | `/workflows` | List available workflows |
| POST | `/workflows/code_patch` | Submit a `code_patch` task |

---

## Limitations

Current limitations include:

- only the coding workflow is active today
- document extraction is still a planned workflow pack, not an implemented one
- public benchmark positioning is not yet the goal
- local hardware constrains which model mixtures are practical at once
- remote escalation may still be limited or intentionally deferred depending on the active benchmark phase
- the biggest claims about Pattern Memory and hierarchical decomposition are still hypotheses to be proven by benchmark evidence

---

## Recommended repository documents

This repo should separate **user-facing documentation** from **maintainer/agent planning**.

### User-facing docs
- `README.md` — what BackboneSDK is, how to set it up, how to run it
- `docs/benchmark-spec.md` — benchmark format and reporting notes
- `docs/architecture-notes.md` — architectural overview

### Maintainer / agent docs
- `PLAN.md` — product thesis, architecture rules, and planning guardrails
- workflow and benchmark execution docs under `docs/`

The separation should be:
- `README.md` explains the product and repo usage
- `PLAN.md` protects the architecture and strategy

---

## Recommended next proving steps

The next high-value steps are:

1. complete the current coding benchmark cycle
2. use the results to refine routing, decomposition, validation, and memory
3. explicitly test “punch above weight” ideas such as Pattern Memory and larger-model decomposition
4. preserve the separation between core SDK, workflow packs, and evaluation layer
5. define and then build the `document_extract` proving workflow

---

## Summary

BackboneSDK is a **general local-first orchestration SDK** intended to replace remote LLM backbones across multiple workflow types through routing, memory, validators, and selective escalation.

Its deeper ambition is to make **small and mid-sized local models competitive beyond their raw weight** through Pattern Memory, hierarchical decomposition, typed workflows, and deterministic validation.

The current coding workflow is the first proving pack. The long-term product is the orchestration substrate underneath it.
