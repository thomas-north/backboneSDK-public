# BackboneSDK — SWE-bench Lite 3-Instance Pilot Plan

**Date:** 2026-04-09
**BackboneSDK version:** Cycle 6G (`qwen2.5-coder:14b` default writer)
**Status:** Complete — pilot run recorded, see `docs/swebench_lite_pilot_results.md`
**Prior result:** `psf__requests-3362` officially resolved under Docker harness (2026-04-09)

---

## 1. Why a 3-Instance Pilot Was the Next Fair Step

`psf__requests-3362` established that the full bridge infrastructure works end-to-end:

- Official SWE-bench dataset verified
- Repo checkout at `base_commit` working
- Model-backed file selector found the correct file without oracle hint
- Section-level synthesis produced a non-destructive 1-line patch
- Bridge-local retry loop operational
- Docker harness completed in under 60 seconds
- Instance officially resolved: **1/1**

One resolved instance does not establish a solve rate. It validates infrastructure. The 3-instance pilot was the next honest step: a small, controlled run to probe whether the bridge generalizes across repos and bug types before any broader claim is made.

**Three instances is the right size because:**
- Large enough to distinguish luck from partial generalization
- Small enough to diagnose each failure individually before scaling
- Keeps the pilot well below the 300-instance threshold needed for a benchmark percentage claim
- Each instance can be run and evaluated within the same day

---

## 2. What We Will and Will Not Claim from a 3-Instance Result

| Claim | Justified after pilot? | Notes |
|---|---|---|
| "BackboneSDK resolved N/3 pilot instances" | Yes | Must state: instances, model, date, harness |
| "BackboneSDK achieves X% on SWE-bench Lite" | No | 3 instances is not a benchmark percentage |
| "BackboneSDK matches leaderboard systems" | No | Local 14B vs frontier agents; not a fair comparison |
| "The pilot instances are representative of Lite" | No | Intentionally filtered for tractability |
| "The bridge infrastructure is validated" | Yes | Already established by psf__requests-3362 |
| "The section-level synthesis generalizes" | Provisional — pending pilot | True only if it produces non-destructive patches on 2+ instances |

The completed pilot is informative even when it does not fully resolve: it identifies whether failure is coming from environment setup, selection, or semantic repair. A 3-instance result still is not a benchmark percentage.

---

## 3. Selected Pilot Instances

Full machine-readable details: `experiments/external_bridge/swebench_lite_pilot_instances.json`

### Instance 1: `sympy__sympy-20590`

- **Repo:** sympy/sympy
- **Edit scope:** 1 file
- **Env complexity:** low
- **Why:** Most cited tractable sympy instance in community analysis. Single-file fix is the cleanest test of the section-level synthesis path. Sympy has ~77 Lite instances with ~48% community baseline resolve rate.
- **Key risk:** sympy codebase is large (~600 Python files); model selector must navigate without oracle hint.
- **Fit:** credible shot

### Instance 2: `pytest-dev__pytest-7168`

- **Repo:** pytest-dev/pytest
- **Edit scope:** 1–2 files
- **Env complexity:** low
- **Why:** Different repo from sympy, self-contained test framework, and a good check that the bridge is not overfit to one codebase style.
- **Key risk:** Boundary over-selection can pull in test or config files instead of the underlying source module.
- **Fit:** credible shot

### Instance 3: `mwaskom__seaborn-3190`

- **Repo:** mwaskom/seaborn
- **Edit scope:** 1–2 files
- **Env complexity:** medium
- **Why:** Adds a third repo and a different bug shape after sympy and pytest, while still staying within the verified candidate subset.
- **Key risk:** Visual/data-path bugs can be more sensitive to exact file/block selection than pure logic issues.
- **Fit:** credible shot

---

## 4. Pre-Run Checklist (Completed)

- [x] Verify each instance ID in live Lite split: `huggingface.co/datasets/SWE-bench/SWE-bench_Lite`
- [x] Retrieve exact fields for each: `base_commit`, `FAIL_TO_PASS`, `problem_statement`
- [x] Confirm the three pilot IDs are in the test split
- [x] Docker Desktop running (verified working from psf__requests-3362 run)
- [x] swebench 4.1.0 installed (verified working)
- [x] Bridge script at `experiments/external_bridge/swebench_bridge.py` used as-is

---

## 5. Success and Failure Criteria

**Success:**
- ≥ 2/3 instances officially resolved under Docker harness
- Non-destructive patches on all 3 (file line counts preserved)
- Section-level synthesis selects the relevant block on all 3 (no full-file truncation)

**Partial success:**
- 1/3 resolved — bridge generalizes partially; worth diagnosing failures before expanding
- Non-destructive patches produced but FAIL_TO_PASS tests fail semantically — synthesis path working, model reasoning is the gap

**Failure:**
- 0/3 resolved — investigate: wrong file selection, destructive patches, or env setup failure
- Empty patches — selector or synthesizer timeout issue

**What each outcome implies:**

| Outcome | Interpretation | Next step |
|---|---|---|
| 3/3 resolved | Strong generalization signal | Expand to remaining 4 candidates, then full-Lite run |
| 2/3 resolved | Partial generalization | Diagnose failure instance, expand cautiously |
| 1/3 resolved | psf__requests-3362 may have been easier than typical | Deep analysis before expanding |
| 0/3 resolved | Infrastructure regression or selector failure | Diagnose before any claim |

---

## 6. What This Pilot Was Not

- Not a benchmark percentage claim
- Not a comparison to leaderboard systems
- Not a validation of the full SWE-bench Lite solve space
- Not a claim about BackboneSDK's general code-repair capability

The pilot result is documented in `docs/swebench_lite_pilot_results.md`, clearly separate from:
- Cycle 1–6G internal benchmark results
- The single-instance bridge result (`psf__requests-3362`)

---

## 7. Relationship to Existing Results

| Result type | Location | Status |
|---|---|---|
| Cycle 1–6G internal benchmarks | `docs/cycle*.md` | Complete — do not aggregate with external |
| Single-instance bridge (`psf__requests-3362`) | `docs/swebench_lite_single_instance_run.md` | 1/1 resolved — infrastructure validated |
| 3-instance pilot | `docs/swebench_lite_pilot_results.md` | Complete |
| Full Lite run (300 instances) | — | Future — requires pilot results first |

All external SWE-bench results must state: benchmark name, instance IDs, model, harness, date. Internal and external results are never aggregated.
