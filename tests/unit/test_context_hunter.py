from backbonesdk.core.artifacts.plan import PlanArtifact
from backbonesdk.core.artifacts.task import TaskRequest
from backbonesdk.core.context_hunter import (
    ContextHunterConfig,
    ContextSignpost,
    hunt_context_window,
    _dir_prefix,
)
from backbonesdk.core.enums import WorkflowType
from backbonesdk.core.workflows.base import PhaseContext
from backbonesdk.core.workflows.code_patch import PlannerPhase


def test_hunt_context_window_activates_signposts_and_promotes_relevant_paths():
    window = hunt_context_window(
        "fix failing validator policy check",
        [
            "src/api/routes.py",
            "src/validators/policy_checks.py",
            "src/workflows/code_patch.py",
            "tests/test_policy.py",
        ],
        entry_files=["src/workflows/code_patch.py"],
    )

    assert "validation" in window.active_signposts
    assert window.selected_paths[0] == "src/workflows/code_patch.py"
    assert "src/validators/policy_checks.py" in window.selected_paths


def test_hunt_context_window_falls_back_to_entry_files_when_goal_is_uninformative():
    window = hunt_context_window(
        "make it better",
        [
            "src/a.py",
            "src/b.py",
            "src/c.py",
        ],
        entry_files=["src/b.py"],
    )

    assert window.selected_paths == ["src/b.py"]
    assert window.top_candidates[0].path == "src/b.py"
    assert "entry file anchor" in window.top_candidates[0].reasons


def test_planner_whole_fixture_uses_context_hunter_to_shrink_selector_window(tmp_path):
    fixture = tmp_path / "fixture"
    src = fixture / "src"
    src.mkdir(parents=True)
    (src / "validator.py").write_text("def validate(x):\n    return x\n")
    for idx in range(14):
        (src / f"helper_{idx}.py").write_text(f"VALUE_{idx} = {idx}\n")

    selector_calls: list[list[str]] = []

    def selector(goal: str, candidates: list[str]) -> list[str]:
        selector_calls.append(list(candidates))
        return ["src/validator.py"]

    task = TaskRequest(
        task_id="t-context",
        workflow=WorkflowType.code_patch,
        repo_path=fixture,
        user_goal="fix validator schema rule",
        context={
            "nl_mode": True,
            "nl_discovery_mode": "whole_fixture",
            "_fixture_dir": fixture,
            "_nl_file_selector": selector,
            "entry_files": ["src/validator.py"],
        },
    )

    artifact = PlannerPhase().run(PhaseContext(task=task))
    assert isinstance(artifact, PlanArtifact)
    assert selector_calls, "selector should have been called"
    assert len(selector_calls[0]) < 15
    assert "src/validator.py" in selector_calls[0]
    assert artifact.target_files == ["src/validator.py"]
    assert any("context hunter narrowed" in risk for risk in artifact.risks)


# ---------------------------------------------------------------------------
# _dir_prefix helper
# ---------------------------------------------------------------------------

def test_dir_prefix_two_levels():
    assert _dir_prefix("src/_pytest/_io/saferepr.py", 2) == "src/_pytest"


def test_dir_prefix_shallow_path():
    # Only one directory level — depth=2 returns the one component it has.
    assert _dir_prefix("lib/argparse.py", 2) == "lib"


def test_dir_prefix_flat_file():
    # No directory at all → empty string (root / flat)
    assert _dir_prefix("saferepr.py", 2) == ""


def test_dir_prefix_depth_one():
    assert _dir_prefix("src/_pytest/_io/saferepr.py", 1) == "src"


def test_dir_prefix_windows_separator():
    assert _dir_prefix("src\\_pytest\\saferepr.py", 2) == "src/_pytest"


# ---------------------------------------------------------------------------
# ContextHunterConfig — tiered defaults
# ---------------------------------------------------------------------------

def test_tiered_is_off_by_default():
    cfg = ContextHunterConfig()
    assert cfg.tiered is False


def test_tiered_config_fields():
    cfg = ContextHunterConfig(tiered=True, tier1_max_dirs=3, tier1_depth=1)
    assert cfg.tiered is True
    assert cfg.tier1_max_dirs == 3
    assert cfg.tier1_depth == 1


# ---------------------------------------------------------------------------
# Tiered hunt_context_window — functional tests
# ---------------------------------------------------------------------------

def _make_large_candidates(n_dirs: int = 6, files_per_dir: int = 4) -> list[str]:
    """Generate a controlled candidate list spread across n_dirs directories."""
    return [
        f"dir_{d}/module_{f}.py"
        for d in range(n_dirs)
        for f in range(files_per_dir)
    ]


def test_tiered_off_single_pass_runs_for_large_set():
    """With tiered=False the result is the same as the default single-pass."""
    candidates = _make_large_candidates()
    signposts = [ContextSignpost(
        name="target",
        goal_terms=["module"],
        path_terms=["module_0"],
        boost=5.0,
    )]
    cfg_single = ContextHunterConfig(tiered=False)
    cfg_tiered = ContextHunterConfig(tiered=True, tier1_max_dirs=6)  # all dirs allowed

    w_single = hunt_context_window("fix module_0", candidates, signposts=signposts, config=cfg_single)
    w_tiered = hunt_context_window("fix module_0", candidates, signposts=signposts, config=cfg_tiered)

    # Both should return the same selected paths when all dirs qualify.
    assert set(w_single.selected_paths) == set(w_tiered.selected_paths)


def test_tiered_does_not_activate_when_candidates_le_max():
    """When candidates ≤ max_candidates, tiered mode falls through to single pass."""
    candidates = ["dir_0/a.py", "dir_1/b.py", "dir_2/c.py"]
    cfg = ContextHunterConfig(tiered=True, max_candidates=12)
    window = hunt_context_window("fix a", candidates, config=cfg)
    # Notes should NOT contain "tiered:" prefix
    assert not any("tiered:" in n for n in window.notes)
    assert window.candidate_count == 3


def test_tiered_narrows_to_top_directories():
    """With 24 candidates across 6 dirs, tier1_max_dirs=2 keeps only 2 dirs."""
    # dir_0 has 'validator' in file names → high signpost score
    # dir_5 has 'router' in file names → moderate signpost score
    # dir_1..4 have generic names → low/zero score
    candidates = (
        [f"dir_0/validator_{i}.py" for i in range(4)] +
        [f"dir_1/generic_{i}.py" for i in range(4)] +
        [f"dir_2/generic_{i}.py" for i in range(4)] +
        [f"dir_3/generic_{i}.py" for i in range(4)] +
        [f"dir_4/generic_{i}.py" for i in range(4)] +
        [f"dir_5/router_{i}.py" for i in range(4)]
    )
    signposts = [
        ContextSignpost(name="validation", goal_terms=["validate"], path_terms=["validator"], boost=5.0),
        ContextSignpost(name="routing", goal_terms=["route"], path_terms=["router"], boost=3.0),
    ]
    cfg = ContextHunterConfig(tiered=True, tier1_max_dirs=2, max_candidates=12)
    window = hunt_context_window(
        "validate and route the request",
        candidates,
        signposts=signposts,
        config=cfg,
    )
    # All selected paths must be from dir_0 or dir_5
    for path in window.selected_paths:
        assert path.startswith("dir_0/") or path.startswith("dir_5/"), (
            f"Unexpected path from wrong directory: {path}"
        )
    # candidate_count reflects the full original set
    assert window.candidate_count == 24
    # narrowed_count is smaller than total
    assert window.narrowed_count <= 8  # at most 4+4 files from 2 dirs
    # Notes include the "tiered:" prefix
    assert any("tiered:" in n for n in window.notes)


def test_tiered_candidate_count_reflects_original_full_count():
    """candidate_count must always be the size of the original input."""
    candidates = [f"dir_{d}/file_{f}.py" for d in range(8) for f in range(3)]
    cfg = ContextHunterConfig(tiered=True, tier1_max_dirs=2, max_candidates=6)
    signposts = [ContextSignpost(
        name="target", goal_terms=["file"], path_terms=["file_0"], boost=4.0
    )]
    window = hunt_context_window("fix file_0", candidates, signposts=signposts, config=cfg)
    assert window.candidate_count == 24


def test_tiered_entry_files_always_survive():
    """Entry files must survive Tier 1 even if their directory scores zero."""
    candidates = (
        [f"hot_dir/validator_{i}.py" for i in range(5)] +
        [f"cold_dir/unrelated_{i}.py" for i in range(5)] +
        ["cold_dir/important_entry.py"]
    )
    signposts = [
        ContextSignpost(name="validation", goal_terms=["validate"], path_terms=["validator"], boost=10.0),
    ]
    cfg = ContextHunterConfig(tiered=True, tier1_max_dirs=1, max_candidates=12)
    window = hunt_context_window(
        "validate schema",
        candidates,
        entry_files=["cold_dir/important_entry.py"],
        signposts=signposts,
        config=cfg,
    )
    # hot_dir files survive because they score high.
    # cold_dir/important_entry.py must survive because it is an entry file.
    assert "cold_dir/important_entry.py" in window.selected_paths


def test_tiered_notes_contain_directory_count():
    candidates = (
        [f"dir_a/good_{i}.py" for i in range(5)] +
        [f"dir_b/bad_{i}.py" for i in range(5)] +
        [f"dir_c/bad_{i}.py" for i in range(5)]
    )
    signposts = [
        ContextSignpost(name="good", goal_terms=["good"], path_terms=["good"], boost=5.0),
    ]
    cfg = ContextHunterConfig(tiered=True, tier1_max_dirs=1, max_candidates=12)
    window = hunt_context_window("fix good module", candidates, signposts=signposts, config=cfg)
    joined = " ".join(window.notes)
    assert "tiered:" in joined
    assert "director" in joined  # "directory" or "directories"


def test_tiered_falls_back_when_all_dirs_score_zero():
    """If no directory scores > 0, tiered falls back to single-pass behaviour."""
    candidates = [f"dir_{d}/file_{f}.py" for d in range(4) for f in range(4)]
    # Signpost uses path terms that match nothing in the candidates
    signposts = [
        ContextSignpost(name="noop", goal_terms=["xyzzy"], path_terms=["xyzzy"], boost=5.0),
    ]
    cfg = ContextHunterConfig(tiered=True, tier1_max_dirs=2, max_candidates=12)
    window = hunt_context_window("xyzzy magic", candidates, signposts=signposts, config=cfg)
    # Falls back → notes should NOT start with "tiered:"
    assert not any("tiered:" in n for n in window.notes)
    # All candidates still considered
    assert window.candidate_count == 16


# ---------------------------------------------------------------------------
# PlannerPhase — _hunter_config injected via task context
# ---------------------------------------------------------------------------

def test_planner_nl_accepts_hunter_config_via_context(tmp_path):
    """PlannerPhase passes _hunter_config to hunt_context_window when present."""
    fixture = tmp_path / "fixture"
    src = fixture / "src"
    src.mkdir(parents=True)
    # Create files across 3 directories; validator_dir is the target
    validator_dir = fixture / "src" / "validators"
    validator_dir.mkdir()
    (validator_dir / "policy.py").write_text("def check(x): return x\n")
    for d in ("auth", "models"):
        (fixture / "src" / d).mkdir()
        for i in range(4):
            (fixture / "src" / d / f"helper_{i}.py").write_text(f"X = {i}\n")

    selected: list[list[str]] = []

    def selector(goal: str, candidates: list[str]) -> list[str]:
        selected.append(list(candidates))
        return [c for c in candidates if "policy" in c]

    from backbonesdk.core.context_hunter import ContextHunterConfig
    tiered_cfg = ContextHunterConfig(tiered=True, tier1_max_dirs=1, max_candidates=6)

    task = TaskRequest(
        task_id="t-tiered",
        workflow=WorkflowType.code_patch,
        repo_path=fixture,
        user_goal="fix validator policy check",
        context={
            "nl_mode": True,
            "nl_discovery_mode": "whole_fixture",
            "_fixture_dir": fixture,
            "_nl_file_selector": selector,
            "_hunter_config": tiered_cfg,
        },
    )
    artifact = PlannerPhase().run(PhaseContext(task=task))
    assert isinstance(artifact, PlanArtifact)
    # The tiered config should have been used — risks record the signpost
    risk_text = " ".join(artifact.risks)
    assert "context hunter" in risk_text
