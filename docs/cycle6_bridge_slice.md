# BackboneSDK Cycle 6 Bridge Slice

Cycle 6 is the repo-derived bridge slice from internal discovery cycles toward externally meaningful local benchmarks.

## What It Is

- A 6-task NL-only bridge slice
- Built from repo-derived CPython bug-fix provenance and module-shaped fixtures
- Run through the current whole-fixture discovery path
- Local-only, deterministic, and repo-contained

## What It Is Not

- A public benchmark claim
- Evidence of broad general-purpose coding capability
- A remote or networked benchmark

## Why It Exists

Earlier cycles established:
- bounded parity on the 3-task slice
- NL parity on the 3-task slice
- 8/8 broader single-file NL
- 4/4 two-file multi-file NL
- 4/4 whole-fixture discovery NL
- 4/4 harder whole-fixture discovery NL

Cycle 6 adds a small repo-derived bridge slice with upstream-like module/file shapes so the benchmark line starts to resemble realistic bug-fix work without changing the current workflow contract.

## Manifest

The Cycle 6 bridge slice is defined at:

`experiments/benchmark_tasks/cycle6_bridge/manifest.json`

Each task uses:
- `nl_context.discovery_mode = "whole_fixture"`
- `nl_context.target_files = []`
- provenance metadata with source repo, commit, summary, and edit-file count

## Results

The recorded benchmark result for this bridge slice is documented here:

`docs/cycle6_bridge_results.md`

## Limitation

This remains a narrow local discovery slice. It is useful for internal validation and benchmarking progression, but it is not evidence that BackboneSDK can do general coding work across arbitrary repositories.
