"""Context hunter — deterministic candidate narrowing before model selection.

The context hunter is intentionally lightweight:
- it reads only path strings, not file contents
- it uses signposts (small heuristic pattern bundles) to activate relevant lanes
- it returns a smaller candidate set plus explicit reasoning

This creates a thin pre-model layer that helps smaller models work inside a
more manageable context window.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

_TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")


class ContextSignpost(BaseModel):
    """Small heuristic bundle used to recognize a context lane."""

    name: str
    description: str = ""
    goal_terms: list[str] = Field(default_factory=list)
    path_terms: list[str] = Field(default_factory=list)
    preferred_suffixes: list[str] = Field(default_factory=list)
    boost: float = 3.0


class ContextCandidate(BaseModel):
    """One scored candidate path produced by the context hunter."""

    path: str
    score: float
    reasons: list[str] = Field(default_factory=list)


class ContextWindow(BaseModel):
    """Narrowed candidate set plus explicit selection reasoning."""

    candidate_count: int
    narrowed_count: int
    selected_paths: list[str] = Field(default_factory=list)
    active_signposts: list[str] = Field(default_factory=list)
    top_candidates: list[ContextCandidate] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ContextHunterConfig(BaseModel):
    """Tuning knobs for deterministic candidate narrowing.

    Tiered hunting
    --------------
    When ``tiered=True`` and the candidate set is larger than ``max_candidates``,
    the hunter runs a two-pass narrowing instead of a single scoring pass:

    Tier 1 — directory-level narrowing (path-only):
        All candidates are scored with the normal per-file logic.  Scores are
        aggregated by parent directory at ``tier1_depth`` path levels.  Only
        files from the top ``tier1_max_dirs`` directories (by aggregated max
        score) proceed to Tier 2.  Entry files always survive regardless of
        their directory score.

    Tier 2 — file-level scoring (path-only):
        The normal signpost scoring runs over the Tier-1-filtered candidate set.
        The top ``max_candidates`` positive-scored files are returned.

    Both passes read only path strings — no file contents are accessed.
    Falls back to a single pass when Tier 1 produces no useful narrowing.
    """

    max_candidates: int = 12
    goal_overlap_boost: float = 2.0
    entry_file_boost: float = 8.0
    sibling_dir_boost: float = 1.5
    init_file_penalty: float = 1.0
    test_file_penalty: float = 0.75
    # Tiered hunting
    tiered: bool = False
    tier1_max_dirs: int = 5
    tier1_depth: int = 2


def default_code_signposts() -> list[ContextSignpost]:
    """Return default signposts for code-oriented workflows."""
    return [
        ContextSignpost(
            name="tests",
            description="Bugfix, assertions, or test generation work.",
            goal_terms=["test", "tests", "pytest", "assert", "failing"],
            path_terms=["test", "tests", "spec", "assert"],
            preferred_suffixes=["_test.py", "test_.py"],
            boost=3.5,
        ),
        ContextSignpost(
            name="validation",
            description="Validation, policy, or schema-heavy work.",
            goal_terms=[
                "validate",
                "validation",
                "validator",
                "policy",
                "schema",
                "rule",
                "check",
            ],
            path_terms=[
                "validate",
                "validator",
                "validation",
                "policy",
                "schema",
                "rule",
                "check",
            ],
            boost=3.0,
        ),
        ContextSignpost(
            name="routing",
            description="Routing, planning, decomposition, or workflow control.",
            goal_terms=[
                "route",
                "routing",
                "planner",
                "plan",
                "workflow",
                "phase",
                "decompose",
            ],
            path_terms=["route", "routing", "planner", "workflow", "phase", "runner"],
            boost=3.0,
        ),
        ContextSignpost(
            name="api_cli",
            description="Command surface and endpoint work.",
            goal_terms=["api", "endpoint", "request", "response", "cli", "command", "flag"],
            path_terms=["api", "route", "routes", "cli", "command"],
            boost=2.5,
        ),
        ContextSignpost(
            name="config",
            description="Configuration and options.",
            goal_terms=[
                "config",
                "configuration",
                "setting",
                "settings",
                "option",
                "options",
                "env",
            ],
            path_terms=["config", "settings", "option", "options"],
            boost=2.5,
        ),
        ContextSignpost(
            name="docs",
            description="Readme and documentation work.",
            goal_terms=["readme", "docs", "document", "documentation", "summary"],
            path_terms=["readme", "docs", "summary", "note"],
            preferred_suffixes=[".md"],
            boost=2.0,
        ),
    ]


def hunt_context_window(
    goal: str,
    candidates: list[str],
    *,
    entry_files: list[str] | None = None,
    signposts: list[ContextSignpost] | None = None,
    config: ContextHunterConfig | None = None,
) -> ContextWindow:
    """Return a narrowed candidate window for the given goal.

    When ``config.tiered`` is ``True`` and there are more candidates than
    ``config.max_candidates``, the hunter runs the two-pass tiered narrowing
    described in ``ContextHunterConfig``.  Otherwise it runs the standard
    single scoring pass.
    """
    cfg = config or ContextHunterConfig()
    deduped_candidates = _dedupe(candidates)
    deduped_entry_files = _dedupe(entry_files or [])
    goal_tokens = _tokenize(goal)
    active_signposts = _active_signposts(goal_tokens, signposts or default_code_signposts())

    if cfg.tiered and len(deduped_candidates) > cfg.max_candidates:
        return _hunt_tiered(
            goal_tokens,
            deduped_candidates,
            deduped_entry_files,
            active_signposts,
            cfg,
        )

    return _hunt_single_pass(
        deduped_candidates,
        deduped_entry_files,
        goal_tokens,
        active_signposts,
        cfg,
    )


def _score_candidates(
    candidates: list[str],
    goal_tokens: set[str],
    entry_files: list[str],
    active_signposts: list[ContextSignpost],
    cfg: ContextHunterConfig,
) -> list[ContextCandidate]:
    """Score *candidates* using goal overlap, entry-file anchors, and signposts.

    Path-only — no file reads.  Used by both single-pass and tiered paths.
    """
    entry_set = set(entry_files)
    scored: list[ContextCandidate] = []
    for index, path in enumerate(candidates):
        score = 0.0
        reasons: list[str] = []
        path_tokens = _tokenize(path)

        overlap = sorted(goal_tokens & path_tokens)
        if overlap:
            score += len(overlap) * cfg.goal_overlap_boost
            reasons.append(f"goal/path overlap: {', '.join(overlap)}")

        if path in entry_set:
            score += cfg.entry_file_boost
            reasons.append("entry file anchor")
        elif active_signposts and _shares_parent(path, entry_files):
            score += cfg.sibling_dir_boost
            reasons.append("shares directory with entry file")

        for signpost in active_signposts:
            matched_terms = sorted(
                path_tokens & {t.lower() for t in signpost.path_terms}
            )
            suffix_match = any(path.endswith(suffix) for suffix in signpost.preferred_suffixes)
            if matched_terms:
                score += signpost.boost + len(matched_terms)
                reasons.append(
                    f"signpost[{signpost.name}] path terms: {', '.join(matched_terms)}"
                )
            elif suffix_match:
                score += signpost.boost
                reasons.append(f"signpost[{signpost.name}] suffix match")

        if path.endswith("__init__.py") and "__init__" not in goal_tokens:
            score -= cfg.init_file_penalty
            reasons.append("penalized __init__.py")

        if (
            _looks_like_test_path(path)
            and "test" not in goal_tokens
            and "pytest" not in goal_tokens
        ):
            score -= cfg.test_file_penalty
            reasons.append("soft penalty for test-heavy path")

        scored.append(
            ContextCandidate(
                path=path,
                score=score,
                reasons=reasons or [f"default order index={index}"],
            )
        )
    return scored


def _select_from_scored(
    scored: list[ContextCandidate],
    deduped_candidates: list[str],
    deduped_entry_files: list[str],
    active_signposts: list[ContextSignpost],
    cfg: ContextHunterConfig,
    notes_prefix: str = "",
) -> ContextWindow:
    """Rank *scored* candidates and build the final ContextWindow."""
    ranked = sorted(
        scored,
        key=lambda item: (item.path not in deduped_entry_files, -item.score, item.path),
    )
    positive_ranked = [c for c in ranked if c.score > 0]
    if positive_ranked:
        selected_paths = [c.path for c in positive_ranked[: cfg.max_candidates]]
        notes_body = (
            f"narrowed by positive score to top "
            f"{len(selected_paths)} of {len(deduped_candidates)} candidates"
        )
    elif deduped_entry_files:
        selected_paths = [p for p in deduped_entry_files if p in set(deduped_candidates)]
        notes_body = "no positive heuristic scores; fell back to entry files"
    else:
        selected_paths = deduped_candidates[: cfg.max_candidates]
        notes_body = "no positive heuristic scores; preserved original order"

    selected_paths = _dedupe(selected_paths)
    notes = [f"{notes_prefix}{notes_body}" if notes_prefix else notes_body]
    return ContextWindow(
        candidate_count=len(deduped_candidates),
        narrowed_count=len(selected_paths),
        selected_paths=selected_paths,
        active_signposts=[sp.name for sp in active_signposts],
        top_candidates=ranked[: min(len(ranked), cfg.max_candidates)],
        notes=notes,
    )


def _hunt_single_pass(
    deduped_candidates: list[str],
    deduped_entry_files: list[str],
    goal_tokens: set[str],
    active_signposts: list[ContextSignpost],
    cfg: ContextHunterConfig,
) -> ContextWindow:
    """Standard single-pass scoring path."""
    scored = _score_candidates(
        deduped_candidates, goal_tokens, deduped_entry_files, active_signposts, cfg
    )
    return _select_from_scored(
        scored, deduped_candidates, deduped_entry_files, active_signposts, cfg
    )


def _dir_prefix(path: str, depth: int) -> str:
    """Return the parent directory at *depth* path levels from the root.

    Examples (depth=2):
        ``"src/_pytest/_io/saferepr.py"``  →  ``"src/_pytest"``
        ``"lib/argparse.py"``              →  ``"lib"``
        ``"saferepr.py"``                  →  ``""``  (no directory)
    """
    normalized = path.replace("\\", "/")
    if "/" not in normalized:
        return ""
    parent = normalized.rsplit("/", 1)[0]
    parts = parent.split("/")
    return "/".join(parts[:depth])


def _hunt_tiered(
    goal_tokens: set[str],
    deduped_candidates: list[str],
    deduped_entry_files: list[str],
    active_signposts: list[ContextSignpost],
    cfg: ContextHunterConfig,
) -> ContextWindow:
    """Two-pass tiered narrowing for large candidate sets.

    Tier 1 — directory aggregation (path-only):
        Score every candidate with the normal per-file logic.  Group scores by
        parent directory at ``cfg.tier1_depth`` levels.  Keep files only from the
        top ``cfg.tier1_max_dirs`` directories (by the max score of any file in
        that directory).  Entry files always survive regardless of directory score.

    Tier 2 — file scoring on the filtered set (path-only):
        Run normal signpost scoring over the Tier-1-filtered candidate set.
        Return the top ``cfg.max_candidates`` positive-scored files.

    Falls back to a single pass when Tier 1 fails to narrow the set (all
    directories score 0, or all files are already in the chosen directories).
    """
    # --- Tier 1: score all candidates, aggregate to directories ---
    all_scored = _score_candidates(
        deduped_candidates, goal_tokens, deduped_entry_files, active_signposts, cfg
    )

    dir_max_score: dict[str, float] = {}
    for candidate in all_scored:
        d = _dir_prefix(candidate.path, cfg.tier1_depth)
        current = dir_max_score.get(d, 0.0)
        if candidate.score > current:
            dir_max_score[d] = candidate.score

    # Select top directories by descending max score; require score > 0.
    sorted_dirs = sorted(dir_max_score.items(), key=lambda kv: (-kv[1], kv[0]))
    top_dirs: set[str] = {d for d, s in sorted_dirs[: cfg.tier1_max_dirs] if s > 0}

    # Always include the directories of entry files.
    entry_set = set(deduped_entry_files)
    for ef in deduped_entry_files:
        top_dirs.add(_dir_prefix(ef, cfg.tier1_depth))

    # --- Filter to Tier-2 candidates ---
    tier2_candidates = [
        p for p in deduped_candidates
        if _dir_prefix(p, cfg.tier1_depth) in top_dirs or p in entry_set
    ]

    # Fall back if Tier 1 produced no useful narrowing.
    if not tier2_candidates or len(tier2_candidates) >= len(deduped_candidates):
        return _hunt_single_pass(
            deduped_candidates, deduped_entry_files, goal_tokens, active_signposts, cfg
        )

    # --- Tier 2: score filtered candidates and build the window ---
    tier2_scored = _score_candidates(
        tier2_candidates, goal_tokens, deduped_entry_files, active_signposts, cfg
    )
    n_dirs = len(top_dirs)
    dir_label = f"{n_dirs} director{'y' if n_dirs == 1 else 'ies'}"
    notes_prefix = (
        f"tiered: tier1 narrowed {len(deduped_candidates)} → "
        f"{len(tier2_candidates)} candidates across {dir_label}; "
        "tier2 "
    )
    # Build ContextWindow using tier2 candidates as the "full" set for display,
    # but preserve the original candidate_count so callers see the true scope.
    window = _select_from_scored(
        tier2_scored, tier2_candidates, deduped_entry_files, active_signposts, cfg,
        notes_prefix=notes_prefix,
    )
    # Override candidate_count to reflect the original full set.
    return ContextWindow(
        candidate_count=len(deduped_candidates),
        narrowed_count=window.narrowed_count,
        selected_paths=window.selected_paths,
        active_signposts=window.active_signposts,
        top_candidates=window.top_candidates,
        notes=window.notes,
    )


def _tokenize(text: str) -> set[str]:
    tokens: set[str] = set()
    for raw in _TOKEN_RE.findall(text.lower()):
        for piece in raw.replace("-", "_").split("_"):
            if len(piece) >= 2:
                tokens.add(piece)
    return tokens


def _active_signposts(
    goal_tokens: set[str],
    signposts: list[ContextSignpost],
) -> list[ContextSignpost]:
    active: list[ContextSignpost] = []
    for signpost in signposts:
        if goal_tokens & {term.lower() for term in signpost.goal_terms}:
            active.append(signpost)
    return active


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            ordered.append(value)
    return ordered


def _shares_parent(path: str, anchors: list[str]) -> bool:
    if "/" not in path:
        return False
    parent = path.rsplit("/", 1)[0]
    return any(
        anchor.rsplit("/", 1)[0] == parent
        for anchor in anchors
        if "/" in anchor
    )


def _looks_like_test_path(path: str) -> bool:
    lowered = path.lower()
    return (
        "/tests/" in lowered
        or lowered.startswith("tests/")
        or lowered.endswith("_test.py")
    )
