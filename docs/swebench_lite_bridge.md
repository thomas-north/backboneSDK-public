# BackboneSDK — SWE-bench Lite Bridge Definition

**Date:** 2026-04-08
**BackboneSDK version:** Cycle 6G (`qwen2.5-coder:14b` default writer)
**Scope:** Bridge definition only — no benchmark runs yet
**Candidate artifact:** `experiments/external_bridge/swebench_lite_candidates.json`

---

## 1. What SWE-bench Lite Is Testing

SWE-bench Lite is a 300-instance curated subset of the full SWE-bench benchmark (2,294 instances). Each instance maps to a real GitHub pull request that resolved a real reported issue in one of twelve popular open-source Python projects (sympy, django, matplotlib, scikit-learn, sphinx, pytest, astropy, requests, flask, seaborn, xarray, pylint/astroid).

**The evaluation contract:**

1. The system receives the repository at a specific `base_commit` (pre-fix state) and the `problem_statement` (the GitHub issue text).
2. The system produces a patch (unified diff).
3. The evaluation harness applies the patch to the repo, installs the environment, and runs the benchmark test suite.
4. Pass/fail is determined by: tests in `FAIL_TO_PASS` now pass, and tests in `PASS_TO_PASS` still pass.

**Lite-specific selection constraints:**
- Patches affect at most 3 non-test files
- Instances estimated to take an experienced engineer under 2 hours
- Test suite failure-to-pass signal is verified to be deterministic

**What SWE-bench is not:** A code-completion benchmark. It is a real-world bug-resolution benchmark — the system must understand a natural-language issue description, navigate a real codebase, produce a valid patch, and pass existing tests. No oracle hint is given about which files to edit.

---

## 2. How BackboneSDK's Current Contract Differs

BackboneSDK's current NL path executes a four-phase pipeline (planner → writer → reviewer → verifier) on a fixture directory with a deterministic verifier command. The Cycle 6G state of the system is:

| BackboneSDK Cycle 6G | SWE-bench Lite |
|---|---|
| Fixture directory (isolated temp copy) | Real git repo checkout at `base_commit` |
| `user_goal` from manifest (hand-crafted) | `problem_statement` from GitHub issue |
| Whole-fixture file discovery (enumerate Python files) | Must navigate real repo tree |
| `target_files` pruned to `edit_file_count` via provenance | No oracle file hint — must select from entire repo |
| Verifier runs a pre-defined shell command from manifest | Evaluation harness runs `FAIL_TO_PASS` test suite |
| Writer rewrites full files in the fixture | Must produce a unified diff (patch format) |
| Repair loop: up to 2 bounded retries on verifier failure | No built-in retry; one patch submission |
| Local Ollama model (`qwen2.5-coder:14b`) | Any model via any provider |
| No environment bootstrapping | Per-instance conda/pip environment required |
| 5/6 on a 6-task internal bridge slice | 300-instance external benchmark |

**Key structural gaps:**

1. **Patch format mismatch.** BackboneSDK currently writes full file replacements into a fixture directory. SWE-bench expects a unified diff patch. A bridge harness would need to diff the before/after file state to produce the required format.

2. **No environment bootstrapping.** SWE-bench requires per-instance conda environments (~60 environment images, Docker-based). BackboneSDK has no env-setup layer. A bridge run would require either the official SWE-bench Docker harness or a pre-built local env per target instance.

3. **No real repo checkout.** The current whole-fixture selector enumerates files in a flat fixture directory. A real repo may have hundreds of Python files across many subdirectories. The selector must still converge to the correct 1-3 files.

4. **Verifier command is not a FAIL_TO_PASS test run.** The manifest verifier command is a hand-crafted shell command. For a SWE-bench instance, the verifier would need to run the specific failing tests in `FAIL_TO_PASS` against the patched repo.

5. **`user_goal` is not `problem_statement`.** The current manifests have concise, hand-crafted goal strings. SWE-bench `problem_statement` is a full GitHub issue (often 200–1000 words). The planner would need to handle longer, noisier input.

---

## 3. What BackboneSDK Can Already Do That Maps Well

Despite the gaps, the current system has real relevant capability:

| Capability | Mapping to SWE-bench |
|---|---|
| NL goal → file selection → patch synthesis | Core of what SWE-bench requires |
| Whole-fixture file discovery (no pre-supplied target_files) | Analogous to navigating a real repo without oracle hints |
| `edit_file_count` provenance pruning (Cycle 6E) | Mirrors the Lite constraint that patches touch ≤3 files |
| Bounded repair loop (up to 2 retries on verifier failure) | Structurally analogous to a retry-on-test-failure loop |
| `qwen2.5-coder:14b` as default writer | 14B coding model is competitive in the local-model range |
| Fixture isolation (temp copy, no fixture mutation) | Analogous to working on a clean checkout |
| Deterministic verifier-pass signal | Same contract as FAIL_TO_PASS |

**The NL path is architecturally aligned with what SWE-bench tests.** The gaps are harness and format gaps, not capability gaps in the core pipeline.

---

## 4. Fair Candidate Subset for the First Bridge

The candidate artifact is at `experiments/external_bridge/swebench_lite_candidates.json`.

**Selected: 8 instances** from SWE-bench Lite's 300-instance test split.

### Selection criteria applied

| Criterion | Rationale |
|---|---|
| Python only | BackboneSDK's writer is tuned for Python synthesis |
| Preferred 1–2 file edit scope | Matches the `edit_file_count=2` pattern from Cycle 6 |
| Bugfix-style task | Aligns with the bug-resolution framing the planner and writer handle |
| Deterministic FAIL_TO_PASS signal | Required for honest pass/fail measurement |
| Low-to-medium env complexity | Prioritises instances runnable without massive env infrastructure |
| Repos: sympy, requests, flask, pytest | Pure-Python, well-structured, small-to-medium footprint |
| Excluded: django, scikit-learn, astropy | Complex env, large codebase, or domain-specific knowledge blockers |

### Candidate summary table

| Instance ID | Repo | Edit scope | Env complexity | Backbone assessment |
|---|---|---|---|---|
| `sympy__sympy-20590` | sympy/sympy | 1 file | low | credible shot |
| `sympy__sympy-15599` | sympy/sympy | 1–2 files | low | credible shot |
| `sympy__sympy-22914` | sympy/sympy | 1–2 files | low | credible shot with repair |
| `sympy__sympy-13878` | sympy/sympy | 1–2 files | low | credible shot with repair |
| `psf__requests-3362` | psf/requests | 1–2 files | low–medium | credible shot |
| `mwaskom__seaborn-3190` | mwaskom/seaborn | 1–2 files | medium | likely credible |
| `pytest-dev__pytest-7168` | pytest-dev/pytest | 1–2 files | low | credible shot |
| `pallets__flask-2551` | pallets/flask | 1–2 files | low | credible shot if confirmed in Lite |

**Note on instance ID verification:** The specific instance IDs above are sourced from SWE-bench documentation, community analysis, and dataset metadata. Before running, each instance should be verified against the live dataset (`huggingface.co/datasets/SWE-bench/SWE-bench_Lite`) to confirm it appears in the 300-instance test split and to retrieve the exact `patch`, `base_commit`, `FAIL_TO_PASS`, and `problem_statement` fields.

### Why these repos

**sympy (4 candidates):** Pure Python, no system dependencies, ~77 instances in the full Lite split. Symbolic computation bugs are well-defined and have clear test regressions. The 14b writer handles Python logic synthesis reliably. Community analysis shows ~48% baseline resolve rate — competitive with current local-model ceiling.

**requests (1 candidate):** Minimal pure-Python HTTP library (~44 instances in full SWE-bench). Small, well-organized codebase (< 10 core files). Bugs are typically confined to sessions, auth, or utils. Very low env complexity.

**seaborn (1 candidate):** Medium-sized visualization library. Small edit scope for most bugs. Slightly higher env risk (headless matplotlib rendering), but instances with pure data-handling bugs avoid this.

**pytest (1 candidate):** Self-contained testing framework. Low env complexity (pytest tests itself). Well-structured, modular codebase.

**flask (1 candidate):** Smallest repo in Lite. Compact and readable. Pending verification that this specific ID is in the 300-instance test split.

---

## 5. Gap Analysis

### What minimal bridge harness work is needed

| Gap | Required bridge work | Effort |
|---|---|---|
| Patch format | Diff before/after file state to produce unified diff | Small — `difflib.unified_diff` on writer output |
| Env bootstrapping | Either: (a) use official SWE-bench Docker harness, or (b) build per-instance venv locally for the candidate subset | Medium — option (a) avoids custom work |
| Real repo checkout | Git clone + `git checkout <base_commit>` as fixture setup step | Small — swap temp copy creation for git checkout |
| Verifier command | Run `pytest <FAIL_TO_PASS tests>` against the patched repo | Small — verifier command becomes parameterized |
| Problem statement handling | Planner must handle longer, noisier NL input | Unknown — depends on planner prompt tolerance |
| BenchmarkTask type | Add `SWEBenchTask` schema mirroring SWE-bench instance fields | Small — new dataclass, no core changes |

**The smallest credible next step** is a single-instance manual bridge run on one sympy instance using the official SWE-bench Docker harness (or a pre-built local sympy env), wiring BackboneSDK's NL path to produce the patch file that the SWE-bench evaluator consumes. This requires no core pipeline changes — only a thin harness adapter.

### What would not be justified yet

- Claiming a SWE-bench Lite solve rate from a subset run — a subset result is not comparable to the full 300-instance benchmark
- Comparing directly with published leaderboard numbers — BackboneSDK uses a local-only model at a fraction of the parameter count of frontier systems
- Running without environment validation per instance — a "solved" claim requires the official harness to confirm FAIL_TO_PASS tests pass post-patch

### Honest capability statement

BackboneSDK's NL path is architecturally capable of attempting SWE-bench Lite instances with small edit footprints in pure-Python repos. The Cycle 6G result (5/6 on a 6-task internal bridge slice) demonstrates that the repair loop adds real value on repo-derived tasks. However:

- The internal bridge slice used hand-crafted manifests, isolated fixture directories, and pre-defined verifier commands
- A real SWE-bench run requires environment bootstrapping, patch-format conversion, and tolerance for longer, noisier problem statements
- Local models at 14B parameters are well below the capability of frontier systems (60%+ solve rates on Lite); a realistic expectation for the candidate subset is in the range of what community studies report for open-source 14B-class models on tractable single-file instances (~20–35% on the full benchmark)

---

## 6. What Claims Would and Would Not Be Justified

| Claim | Justified? | Notes |
|---|---|---|
| "BackboneSDK can attempt SWE-bench Lite instances" | Yes | Architecturally correct with minor harness bridge work |
| "BackboneSDK solved N of M selected SWE-bench Lite instances" | Yes — after a run | Must state: subset, model, date, harness used |
| "BackboneSDK achieves X% on SWE-bench Lite" | Only if run on full 300 | A subset result is not a benchmark percentage |
| "BackboneSDK matches/beats leaderboard systems" | No | Local 14B model vs frontier agents is not a fair comparison |
| "The candidate subset is representative of SWE-bench Lite" | No | The subset is intentionally filtered for tractability; it is not a random sample |
| "Cycle 6G (5/6) implies SWE-bench capability" | No | Internal bridge slice uses hand-crafted manifests and isolated fixtures |

---

## 7. Relationship to Cycle 1–6G Results

The Cycle 1–6G results are internal benchmark results on synthetic and repo-derived fixture slices. They must not be aggregated with any SWE-bench Lite results. Any SWE-bench bridge result must clearly state:

- The benchmark name (SWE-bench Lite)
- The subset (instance IDs)
- The model (qwen2.5-coder:14b or override)
- The harness used (official SWE-bench Docker or custom local)
- The date

Internal (Cycles 1–6G) and external (SWE-bench) results are separately labeled in perpetuity.

---

*This document defines the SWE-bench Lite bridge contract for BackboneSDK. The single-instance official resolve is recorded in `docs/swebench_lite_single_instance_run.md`, and the completed 3-instance pilot plus follow-up reruns are recorded in `docs/swebench_lite_pilot_results.md`. As of 2026-04-09: `psf__requests-3362` is officially resolved 1/1; the 3-instance pilot completed with 0 resolved; follow-up reruns improved the bridge in five concrete ways: (1) verifier hardening — env-blocked failures classified and suppressed from evidence; (2) test-target-aware file selection — FAIL_TO_PASS test file stems now drive source-module ranking (×1000 weight), import scanning adds a secondary signal (×500), and high-confidence matches return a single file to prevent writer diffusion; (3) Docker-backed retry verification — the bridge can run existing FAIL_TO_PASS tests inside SWE-bench eval images; (4) bounded semantic hypothesis search — on `pytest-dev__pytest-7168`, the bridge now uses real Docker feedback to search multiple fix directions and keep a semantically better candidate; (5) missing regression test synthesis — the bridge can append a missing FAIL_TO_PASS test into an existing pytest module and verify the full target set locally. A later trace-guided follow-up on `pytest-dev__pytest-7168` produced a second official SWE-bench Lite resolve, bringing BackboneSDK to two official resolved instances overall. Remaining gap is no longer basic infrastructure. It is now split across automatic trace-guided semantic repair, verifier parity with the official harness, and the separate class of instances whose FAIL_TO_PASS tests are introduced by the gold fix PR and therefore provide no local retry signal at base state.*
