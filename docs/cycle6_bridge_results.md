# BackboneSDK Cycle 6 Bridge Results

**Manifest:** `experiments/benchmark_tasks/cycle6_bridge/manifest.json`
**Scope:** 6-task NL-only bridge slice, `whole_fixture`, empty `target_files`

## Purpose

Cycle 6 is the repo-derived bridge slice between the internal discovery cycles and more externally meaningful local benchmarks. It is still a narrow, deterministic, local-only benchmark, but it uses realistic upstream-derived bug semantics instead of the earlier synthetic bridge slices.

## Limitation

This result is meaningful progress toward external relevance, but it is not evidence of public-benchmark parity or general-purpose coding capability. The repair loop is bounded, local-only, and limited to verifier-guided retries in NL tasks.

## Run Summary

| Run | Total | Passed | Failed | Skipped | Error |
|---|---:|---:|---:|---:|---:|
| Dry-run baseline | `bfeb614e-4fdf-4ac6-bcc5-be64fd76f110` | 6 | 0 | 0 | 0 |
| First full run, before repair loop | `a39f9393-515f-4da3-bf4d-a1c1be1696fa` | 1 | 5 | 0 | 0 |
| Full run after bounded repair loop | `018b8aca-0c43-4bec-8298-2815ed592db3` | 4 | 2 | 0 | 0 |

The bridge slice improved from **1/6** on the first full run to **4/6** after the bounded verifier-guided repair loop.

## Per-Task Outcomes

| Task ID | Outcome | Attempt Count | Repair Used |
|---|---|---:|---|
| c6-001 | failed | 3 | yes |
| c6-002 | passed | 2 | yes |
| c6-003 | passed | 2 | yes |
| c6-004 | passed | 2 | yes |
| c6-005 | passed | 1 | no |
| c6-006 | failed | 3 | yes |

## What Improved

- The first full run shows the NL path can solve at least one repo-derived bridge task without repair.
- The bounded repair loop recovered three additional tasks by feeding verifier failures back into the NL workflow.
- The result recording now makes the retry behavior visible through `attempt_count` and `repair_used`.

## What Still Failed

- Two tasks remained unresolved after the bounded retry budget was exhausted.
- The failures show that repair helps, but it is not a general solution to semantic patch synthesis.
- The slice is still local-only and deterministic, with no remote escalation path.

## Interpretation

Cycle 6 demonstrates a real bridge result: repo-derived tasks can move from 1/6 to 4/6 after a bounded verifier-guided repair loop. That is a meaningful runtime improvement, but it remains a narrow benchmark slice. It does not imply general coding capability across arbitrary repositories.

---

**Model study extension:** A subsequent three-model comparison on this same slice (Cycle 6G) showed that promoting the default writer model to `qwen2.5-coder:14b` raises the ceiling to **5/6**. See `docs/cycle6_model_study.md` for the full comparison.

