# Context Hunter and Matrix Extraction

This note captures how the two current amplification ideas fit the existing
BackboneSDK architecture.

## Idea 1: Thin Context Hunter Before the Primary Model

BackboneSDK already had a workflow-specific version of this idea inside the
whole-fixture selector path for `code_patch`. The repo now has a first-class,
reusable context hunter in `backbonesdk/core/context_hunter.py`.

What it does:

- reads only candidate paths, not file contents
- activates small signposts from the task goal
- scores candidates deterministically
- preserves entry-file anchors
- returns a narrowed candidate window before model selection

Current integration:

- `PlannerPhase._run_nl()` now runs the context hunter before the
  whole-fixture model selector
- the selector only sees the narrowed candidate window
- planner risks record when narrowing happened and which signposts were active
- `BenchmarkRunner` now forwards `entry_files` into workflow context so the
  hunter can use benchmark provenance

Why this matters:

- the pre-model layer is fast and cheap
- smaller models see less irrelevant context
- narrowing logic is inspectable and deterministic rather than hidden inside a
  prompt

## Idea 2: Matrix-Style Extraction With Structured Worker Reports

BackboneSDK already has typed workflow artifacts, but it did not have a clean
schema for cross-worker progress reporting. The repo now has
`backbonesdk/core/extraction_reports.py`.

It provides:

- `ExtractionAxis` for matrix lanes
- `WorkerStatusReport` for per-worker progress
- `ExtractionMatrix` for top-level coordination
- markdown rendering for file-based handoff

This is intended for future decomposition-heavy workflows such as
`document_extract`, where multiple small workers may each own one extraction
lane and report progress through JSON/YAML/markdown artifacts instead of prose.

## Recommended Next Step

The next meaningful extension is to make the context hunter pluggable by
workflow family:

1. add workflow-specific signpost sets
2. let planner/reviewer retrieve them through a small registry
3. store successful signpost patterns as pattern memory entries
4. use `ExtractionMatrix` reports as the coordination layer for decomposed
   document or extraction workflows

That path stays aligned with the repo's thesis: make smaller local models more
competitive by architecture rather than by pretending they can absorb the whole
problem at once.
