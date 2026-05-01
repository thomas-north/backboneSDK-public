"""CodePatchWorkflow — four-phase local code-patch implementation.

Phase execution order
---------------------
1. PlannerPhase  → PlanArtifact
2. WriterPhase   → WorkArtifact
3. ReviewerPhase → ReviewArtifact
4. VerifierPhase → VerificationArtifact

Execution modes
---------------
Bounded mode (default):
  The writer applies a pre-computed edit list that the caller supplies in
  ``task.context["edits"]``.  Each entry must be a dict with ``"path"``
  (str) and ``"content"`` (str).  The planner selects target files from
  ``context["target_files"]`` or derives them from the edit paths.

Natural-language mode (``task.context["nl_mode"] = True``):
  The planner reads allowed target files and produces a structured plan.
  The writer synthesises file content from the plan goal using a model
  callable injected via ``task.context["_nl_synthesizer"]``.  If no
  synthesizer is injected, the writer falls back to the default Ollama
  provider (requires a live Ollama instance).

  Two planner discovery modes are supported (``nl_discovery_mode``):
  - ``explicit``: planner reads files listed in ``target_files`` (default).
  - ``whole_fixture``: planner enumerates ``.py`` candidates from the fixture
    directory and uses a selector to choose relevant files.

  The writer only writes files listed in ``PlanArtifact.target_files``
  and never creates new files.

Other design constraints
------------------------
- All shell execution goes through ShellTool / DEFAULT_POLICY (Phase 4).
- Reviewer never mutates files.
- Verifier logic is deterministic.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from backbonesdk.core.artifacts.base import BaseArtifact
from backbonesdk.core.artifacts.plan import ContextWindowMetadata, PlanArtifact
from backbonesdk.core.artifacts.review import ReviewArtifact
from backbonesdk.core.artifacts.task import TaskRequest
from backbonesdk.core.artifacts.verification import CheckResult, VerificationArtifact
from backbonesdk.core.artifacts.work import EditRecord, WorkArtifact
from backbonesdk.core.context_hunter import ContextWindow, hunt_context_window
from backbonesdk.core.enums import ApprovalStatus, PhaseLabel, VerificationStatus, WorkflowType
from backbonesdk.core.signpost_registry import get_signposts
from backbonesdk.core.tools.base import ToolError
from backbonesdk.core.tools.file_tools import list_directory, read_file, write_file
from backbonesdk.core.tools.shell_tools import ShellTool
from backbonesdk.core.workflows.base import AbstractPhase, AbstractWorkflow, PhaseContext

# Sentinel surfaced to tests and callers to document the v0 contract.
V0_EDITS_REQUIRED = (
    "CodePatchWorkflow v0 requires caller-supplied edits in "
    "task.context['edits'].  Code synthesis from goal alone is not yet implemented."
)

# ---------------------------------------------------------------------------
# NL synthesis helpers
# ---------------------------------------------------------------------------

# Generous inference timeout for large local models (gemma4:26b etc.).
# The default OllamaConfig.timeout (60s) is tuned for API calls and health
# checks; model inference on large models takes longer.
_NL_INFERENCE_TIMEOUT: float = 300.0

_FENCE_RE = re.compile(r"^```[^\n]*\n(.*?)```\s*$", re.DOTALL)


def _strip_fencing(text: str) -> str:
    """Remove a single outermost markdown code fence if present."""
    m = _FENCE_RE.match(text.strip())
    return m.group(1) if m else text


def _make_default_nl_synthesizer(model: str | None = None) -> Callable[[str, str], str]:
    """Return a synthesizer backed by the default OllamaProvider (writer model).

    The synthesizer takes ``(current_file_content, task_goal)`` and returns the
    complete new file content.  It prompts the model for a full-file replacement
    and strips any markdown code fencing from the response.

    Parameters
    ----------
    model:
        Override the model name used for synthesis.  When ``None`` (the default),
        uses ``ModelConfig().writer`` from the active configuration.

    Raises ``ProviderError`` if Ollama is unreachable or the model is not found.
    This propagates as an ``open_issues`` entry in the ``WorkArtifact`` — the
    workflow does not catch it at this layer.
    """
    from backbonesdk.core.config import ModelConfig, OllamaConfig
    from backbonesdk.core.providers.base import GenerateRequest
    from backbonesdk.core.providers.ollama import OllamaProvider

    config = OllamaConfig(timeout=_NL_INFERENCE_TIMEOUT)
    model_cfg = ModelConfig()
    resolved_model = model if model is not None else model_cfg.writer
    provider = OllamaProvider(config)

    def synthesize(file_content: str, goal: str) -> str:
        prompt = (
            f"{goal}\n\n"
            f"Current file content:\n```\n{file_content}\n```\n\n"
            "Requirements:\n"
            "- Make only the minimal change needed to satisfy the task.\n"
            "- Preserve all existing behaviour that the task does not ask you to change.\n"
            "- Return ONLY the complete corrected file content.\n"
            "- Do not include any explanation, markdown fencing, or commentary.\n"
            "- The file content must be valid Python."
        )
        response = provider.generate(
            GenerateRequest(
                model=resolved_model,
                prompt=prompt,
                temperature=0.0,
            )
        )
        return _strip_fencing(response.content)

    return synthesize


# ---------------------------------------------------------------------------
# Whole-fixture file discovery helpers
# ---------------------------------------------------------------------------

_EXCLUDE_DIRS = {"__pycache__", "logs"}


def _is_candidate(path: Path, fixture_root: Path) -> bool:
    """Return True if *path* is a .py file that should be offered as a candidate.

    Excluded:
    - Non-``.py`` files (including ``.pyc``)
    - Any path component that is a hidden directory/file (starts with ``.``)
    - Any path component that is in ``_EXCLUDE_DIRS``
    """
    if path.suffix != ".py":
        return False
    try:
        rel = path.relative_to(fixture_root)
    except ValueError:
        return False
    for part in rel.parts:
        if part.startswith(".") or part in _EXCLUDE_DIRS:
            return False
    return True


def _enumerate_candidates(fixture_root: Path) -> list[str]:
    """Return sorted relative paths of all candidate .py files under *fixture_root*."""
    candidates: list[str] = []
    for p in sorted(fixture_root.rglob("*.py")):
        if _is_candidate(p, fixture_root):
            candidates.append(str(p.relative_to(fixture_root)))
    return candidates


_FILE_SELECTOR_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "selected_files": {
            "type": "array",
            "items": {"type": "string"},
        }
    },
    "required": ["selected_files"],
}


def _make_default_nl_file_selector(
    model: str | None = None,
) -> Callable[[str, list[str]], list[str]]:
    """Return a structured model-backed file selector using the default OllamaProvider.

    The selector takes ``(user_goal, candidates)`` and returns a subset of
    ``candidates`` that need to be edited to satisfy the goal.

    Parameters
    ----------
    model:
        Override the model name used for file selection.  When ``None`` (the
        default), uses ``ModelConfig().writer`` from the active configuration.

    Uses ``generate_structured`` with a JSON schema requiring
    ``{"selected_files": [...]}`` so the response is always machine-readable
    rather than depending on line-by-line text parsing.

    Normalization contract:
    - Files not in the candidate set are silently dropped.
    - Duplicates are removed.
    - The returned order follows candidate order, not model output order.
    - If the structured call fails or yields no valid files, an empty list is
      returned; the planner's existing empty-selection path handles it honestly.

    Raises ``ProviderError`` if Ollama is unreachable — propagates to the caller.
    """
    from backbonesdk.core.config import ModelConfig, OllamaConfig
    from backbonesdk.core.providers.base import StructuredGenerateRequest
    from backbonesdk.core.providers.ollama import OllamaProvider

    config = OllamaConfig(timeout=_NL_INFERENCE_TIMEOUT)
    model_cfg = ModelConfig()
    resolved_model = model if model is not None else model_cfg.writer
    provider = OllamaProvider(config)

    def select(user_goal: str, candidates: list[str]) -> list[str]:
        candidates_block = "\n".join(f"- {c}" for c in candidates)
        prompt = (
            f"Task: {user_goal}\n\n"
            f"Available files:\n{candidates_block}\n\n"
            'Return a JSON object with key "selected_files" listing the file paths '
            "that need to be edited to complete the task. "
            "Include only files from the list above that require changes."
        )
        response = provider.generate_structured(
            StructuredGenerateRequest(
                model=resolved_model,
                prompt=prompt,
                temperature=0.0,
                output_schema=_FILE_SELECTOR_SCHEMA,
            )
        )
        raw_selected: list = response.data.get("selected_files", [])

        # Normalize: iterate candidates in order so the result order is always
        # deterministic and candidate-ordered, regardless of model output order.
        # Files not returned by the model and duplicates are both dropped.
        raw_set = set(f for f in raw_selected if isinstance(f, str))
        selected: list[str] = []
        for candidate in candidates:
            if candidate in raw_set and candidate not in selected:
                selected.append(candidate)
        return selected

    return select


# ---------------------------------------------------------------------------
# Phase 1 — Planner
# ---------------------------------------------------------------------------

class PlannerPhase:
    """Reads TaskRequest, selects target files, produces PlanArtifact.

    Target file selection priority:
    1. ``task.context["target_files"]`` — explicit caller hints (authoritative).
    2. Paths derived from ``task.context["edits"]`` when no explicit targets given.
    3. Python files discovered by scanning the repo root (up to 20, lowest confidence).

    Confidence: 0.9 when targets are explicitly provided, 0.6 on repo scan.

    v0: the planner does not infer target files from task.user_goal.
    """

    name = "planner"
    max_retries = 0

    def run(self, ctx: PhaseContext) -> BaseArtifact:
        task = ctx.task

        if task.context.get("nl_mode"):
            return self._run_nl(ctx)
        return self._run_bounded(ctx)

    def _run_bounded(self, ctx: PhaseContext) -> BaseArtifact:
        """Bounded mode: existing behavior unchanged."""
        task = ctx.task
        repo_root = task.repo_path

        explicit_targets: list[str] = list(task.context.get("target_files", []))
        target_files: list[str]

        if explicit_targets:
            # Caller-provided targets are authoritative; do not augment from edits.
            target_files = explicit_targets
            confidence = 0.9
            discovery_note = "explicit target_files from context"
        else:
            # Derive from edit paths when no explicit targets given.
            target_files = []
            for edit in task.context.get("edits", []):
                path = edit.get("path", "")
                if path and path not in target_files:
                    target_files.append(path)

            if target_files:
                confidence = 0.9
                discovery_note = "target files derived from edit list"
            else:
                # Last resort: scan repo root for Python files.
                try:
                    result = list_directory(repo_root, repo_root, "*.py")
                    target_files = [
                        line for line in result.output.splitlines() if line
                    ][:20]
                except ToolError:
                    target_files = []
                confidence = 0.6
                discovery_note = "target files discovered by repo scan (low confidence)"

        steps = [
            f"Apply edits to: {', '.join(target_files) or '(none identified)'}",
            "Review edits for coverage and overreach against task goal",
            "Verify files exist and content is non-empty",
        ]

        risks: list[str] = []
        if not target_files:
            risks.append("No target files identified — edits may be a no-op")
        if confidence < 0.7:
            risks.append(f"Low confidence ({confidence}): {discovery_note}")
        if not task.context.get("edits"):
            risks.append(V0_EDITS_REQUIRED)

        return PlanArtifact(
            task_id=task.task_id,
            phase=PhaseLabel.plan,
            summary=task.user_goal,
            target_files=target_files,
            steps=steps,
            risks=risks,
            confidence=confidence,
        )

    def _run_nl(self, ctx: PhaseContext) -> BaseArtifact:
        """Natural-language mode: read target files and produce a structured plan.

        ``explicit`` mode (default):
            Reads each file listed in ``task.context["target_files"]`` (the
            allowed set supplied by the benchmark harness).  No files outside
            the allowed list are read.

        ``whole_fixture`` mode:
            Enumerates all candidate ``.py`` files under the fixture directory
            (supplied via ``task.context["_fixture_dir"]``), passes them to a
            selector callable (``task.context["_nl_file_selector"]`` or the
            default Ollama selector), validates the selection against the
            candidate set, then reads the validated files.

            If discovery fails (no candidates, empty selection, selector error)
            the planner returns a ``PlanArtifact`` with empty ``target_files``
            and ``confidence=0.0`` — it does not raise.
        """
        task = ctx.task
        repo_root = task.repo_path
        discovery_mode = task.context.get("nl_discovery_mode", "explicit")

        risks: list[str] = []
        _hunter_metadata: ContextWindowMetadata | None = None

        if discovery_mode == "whole_fixture":
            fixture_dir: Path = task.context.get("_fixture_dir") or repo_root
            candidates = _enumerate_candidates(fixture_dir)
            entry_files = list(task.context.get("entry_files", []))

            if not candidates:
                risks.append(
                    "whole_fixture discovery found no candidate .py files in fixture"
                )
                return PlanArtifact(
                    task_id=task.task_id,
                    phase=PhaseLabel.plan,
                    summary=f"NL plan (whole_fixture, no candidates): {task.user_goal}",
                    target_files=[],
                    steps=[],
                    risks=risks,
                    confidence=0.0,
                )

            hunter_window: ContextWindow | None = None
            raw_hunter = task.context.get("_context_hunter")
            try:
                if raw_hunter is not None:
                    try:
                        hunted = raw_hunter(
                            task.user_goal,
                            candidates,
                            entry_files=entry_files,
                        )
                    except TypeError:
                        hunted = raw_hunter(task.user_goal, candidates)
                    hunter_window = ContextWindow.model_validate(hunted)
                else:
                    hunter_window = hunt_context_window(
                        task.user_goal,
                        candidates,
                        entry_files=entry_files,
                        signposts=get_signposts(WorkflowType.code_patch),
                        config=task.context.get("_hunter_config"),
                    )
            except Exception as exc:  # noqa: BLE001
                risks.append(f"context hunter failed: {exc}")

            selector_candidates = candidates
            if hunter_window is not None:
                if hunter_window.selected_paths:
                    selector_candidates = list(hunter_window.selected_paths)
                if hunter_window.candidate_count > hunter_window.narrowed_count:
                    risks.append(
                        "context hunter narrowed whole_fixture candidates from "
                        f"{hunter_window.candidate_count} to {hunter_window.narrowed_count}"
                    )
                if hunter_window.active_signposts:
                    risks.append(
                        "context hunter signposts: "
                        + ", ".join(hunter_window.active_signposts)
                    )
                _hunter_metadata = ContextWindowMetadata(
                    active_signpost_names=list(hunter_window.active_signposts),
                    selected_paths=list(hunter_window.selected_paths),
                    candidate_count=hunter_window.candidate_count,
                    narrowed_count=hunter_window.narrowed_count,
                )

            # Invoke selector: injected for tests, default Ollama for production.
            raw_selector = task.context.get("_nl_file_selector")
            if raw_selector is not None:
                selector_fn = raw_selector
            else:
                selector_fn = _make_default_nl_file_selector()

            try:
                selected = selector_fn(task.user_goal, selector_candidates)
            except Exception as exc:  # noqa: BLE001
                risks.append(f"whole_fixture selector failed: {exc}")
                return PlanArtifact(
                    task_id=task.task_id,
                    phase=PhaseLabel.plan,
                    summary=f"NL plan (whole_fixture, selector error): {task.user_goal}",
                    target_files=[],
                    steps=[],
                    risks=risks,
                    confidence=0.0,
                    hunter_metadata=_hunter_metadata,
                )

            # Validate: drop any selected file not in the candidate set.
            candidate_set = set(selector_candidates)
            invalid = [f for f in selected if f not in candidate_set]
            allowed_targets = [f for f in selected if f in candidate_set]
            if invalid:
                risks.append(
                    f"Selector returned files outside candidate set (dropped): "
                    f"{', '.join(invalid)}"
                )
            if not allowed_targets:
                risks.append("whole_fixture selector returned no valid files")
                return PlanArtifact(
                    task_id=task.task_id,
                    phase=PhaseLabel.plan,
                    summary=f"NL plan (whole_fixture, no valid selection): {task.user_goal}",
                    target_files=[],
                    steps=[],
                    risks=risks,
                    confidence=0.0,
                    hunter_metadata=_hunter_metadata,
                )
        else:
            # explicit mode: use the pre-specified target_files from context.
            allowed_targets = list(task.context.get("target_files", []))

        file_summaries: list[str] = []
        unreadable: list[str] = []

        for rel_path in allowed_targets:
            full = repo_root / rel_path
            try:
                result = read_file(full, repo_root)
                line_count = len(result.output.splitlines())
                file_summaries.append(f"{rel_path} ({line_count} lines read)")
            except ToolError as exc:
                unreadable.append(f"{rel_path}: {exc}")

        steps = [
            f"Context lane: {discovery_mode}",
            f"Read target file(s): {', '.join(allowed_targets) or '(none specified)'}",
            f"Goal: {task.user_goal}",
            "Identify the change required in each target file to satisfy the goal",
            "Writer phase will synthesise and apply the edit",
        ]

        if unreadable:
            risks.extend(f"Could not read: {e}" for e in unreadable)
        if not allowed_targets:
            risks.append("No target_files specified — planner has nothing to read")

        confidence: float = 0.8 if file_summaries and not unreadable else 0.4

        summary = (
            f"NL plan for: {task.user_goal} "
            f"[files read: {', '.join(file_summaries) or 'none'}]"
        )

        return PlanArtifact(
            task_id=task.task_id,
            phase=PhaseLabel.plan,
            summary=summary,
            target_files=allowed_targets,
            steps=steps,
            risks=risks,
            confidence=confidence,
            hunter_metadata=_hunter_metadata,
        )


# ---------------------------------------------------------------------------
# Phase 2 — Writer
# ---------------------------------------------------------------------------

class WriterPhase:
    """Applies edits to target files.

    Two modes, selected by ``task.context.get("nl_mode")``:

    Bounded mode (default):
        Reads edits from ``task.context["edits"]`` and writes them verbatim.
        Only files in ``PlanArtifact.target_files`` are written.

    NL mode (``nl_mode=True``):
        Synthesises file content from the task goal using the callable in
        ``task.context["_nl_synthesizer"]``.  If no synthesizer is supplied,
        falls back to ``_make_default_nl_synthesizer()`` (requires Ollama).
        Only files in ``PlanArtifact.target_files`` are written.
        No new files are created; the writer does not read or touch files
        outside the allowed list.

    In both modes the output is a ``WorkArtifact`` with the same schema.
    Failures are recorded in ``open_issues`` rather than raising, so the
    reviewer and verifier can measure the real outcome.
    """

    name = "writer"
    max_retries = 1

    def run(self, ctx: PhaseContext) -> BaseArtifact:
        if ctx.task.context.get("nl_mode"):
            return self._run_nl(ctx)
        return self._run_bounded(ctx)

    def _run_bounded(self, ctx: PhaseContext) -> BaseArtifact:
        """Bounded mode: apply caller-supplied edits. Behavior unchanged from v0."""
        task = ctx.task
        repo_root = task.repo_path

        plan = ctx.latest_artifact("plan")
        if plan is None or not isinstance(plan, PlanArtifact):
            raise RuntimeError("WriterPhase requires a PlanArtifact from the planner")

        allowed_paths = set(plan.target_files)
        raw_edits: list[dict] = list(task.context.get("edits", []))

        edits: list[EditRecord] = []
        commands_run: list[str] = []
        open_issues: list[str] = []

        if not raw_edits:
            open_issues.append(V0_EDITS_REQUIRED)

        for raw in raw_edits:
            path_str = raw.get("path", "")
            content = raw.get("content", "")
            old_content = raw.get("old_content")

            if not path_str:
                open_issues.append("Skipped edit with missing 'path' field")
                continue

            if allowed_paths and path_str not in allowed_paths:
                open_issues.append(
                    f"Skipped edit for '{path_str}' — not in plan target_files"
                )
                continue

            target = repo_root / path_str
            try:
                write_file(target, content, repo_root)
                edits.append(
                    EditRecord(
                        path=path_str, old_content=old_content, new_content=content
                    )
                )
                commands_run.append(f"write_file({path_str!r})")
            except ToolError as exc:
                open_issues.append(f"Failed to write '{path_str}': {exc}")

        return WorkArtifact(
            task_id=task.task_id,
            phase=PhaseLabel.work,
            edits=edits,
            commands_run=commands_run,
            open_issues=open_issues,
            self_assessed_confidence=plan.confidence,
        )

    def _run_nl(self, ctx: PhaseContext) -> BaseArtifact:
        """NL mode: synthesise and write file content from the task goal.

        For each file in ``PlanArtifact.target_files``:
        1. Read the current content via ``read_file`` (policy-enforced).
        2. Call the synthesizer with ``(current_content, task.user_goal)``.
        3. Strip any markdown code fencing from the response.
        4. Write the result via ``write_file`` (policy-enforced).

        Files outside ``target_files`` are never touched.  No new files are
        created.  Any failure (read error, synthesis error, write error) is
        recorded in ``open_issues`` rather than raising, so the reviewer and
        verifier measure the real outcome.
        """
        task = ctx.task
        repo_root = task.repo_path

        plan = ctx.latest_artifact("plan")
        if plan is None or not isinstance(plan, PlanArtifact):
            raise RuntimeError("WriterPhase (NL mode) requires a PlanArtifact")

        # Synthesizer: injected by the benchmark runner for tests and production.
        # Falls back to Ollama if absent (requires live Ollama instance).
        synthesizer: Callable[[str, str], str] = (
            task.context.get("_nl_synthesizer") or _make_default_nl_synthesizer()
        )

        edits: list[EditRecord] = []
        commands_run: list[str] = []
        open_issues: list[str] = []

        expected_outcome: str = task.context.get("expected_outcome", "") or ""

        for rel_path in plan.target_files:
            full = repo_root / rel_path

            # Read current content — restricted to repo_root by read_file.
            try:
                current_content = read_file(full, repo_root).output
            except ToolError as exc:
                open_issues.append(f"Cannot read '{rel_path}': {exc}")
                continue

            # Build an enriched goal string: file path + task goal + expected outcome.
            # This is passed as the `goal` arg to the synthesizer so the default
            # Ollama prompt receives full context without changing the synthesizer
            # signature.  Test-injected synthesizers receive the same string but
            # typically ignore it, using only file_content.
            synthesis_goal = f"File: {rel_path}\nTask: {task.user_goal}"
            if expected_outcome:
                synthesis_goal += f"\nExpected outcome: {expected_outcome}"

            # Synthesise new content.
            try:
                new_content = synthesizer(current_content, synthesis_goal)
            except Exception as exc:  # noqa: BLE001
                open_issues.append(f"Synthesis failed for '{rel_path}': {exc}")
                continue

            new_content = _strip_fencing(new_content)

            if not new_content.strip():
                open_issues.append(
                    f"Synthesis returned empty content for '{rel_path}' — file not written"
                )
                continue

            # Write — restricted to repo_root by write_file.
            try:
                write_file(full, new_content, repo_root)
                edits.append(
                    EditRecord(
                        path=rel_path,
                        old_content=current_content,
                        new_content=new_content,
                    )
                )
                commands_run.append(f"nl_write_file({rel_path!r})")
            except ToolError as exc:
                open_issues.append(f"Failed to write '{rel_path}': {exc}")

        return WorkArtifact(
            task_id=task.task_id,
            phase=PhaseLabel.work,
            edits=edits,
            commands_run=commands_run,
            open_issues=open_issues,
            self_assessed_confidence=plan.confidence,
        )


# ---------------------------------------------------------------------------
# Phase 3 — Reviewer
# ---------------------------------------------------------------------------

class ReviewerPhase:
    """Compares WorkArtifact to PlanArtifact and TaskRequest.

    Reviewer NEVER mutates files.  It reasons deterministically about:

    Plan/work alignment:
    - Whether every target file in the plan was actually edited (coverage).
    - Whether any edits went to files outside the plan (overreach).
    - Whether the writer flagged open issues.

    Task alignment (minimal, deterministic):
    - If task.constraints is non-empty, each constraint is checked against
      the writer's open_issues.  A constraint keyword found in an open issue
      is flagged as potentially unmet.
    - If no edits were made and the task goal is non-empty, a warning is
      raised that the goal may not have been addressed.

    Approval rules:
    - approved   — no issues found
    - conditional — coverage gaps or unmet constraint hints, no overreach
    - rejected   — overreach detected
    """

    name = "reviewer"
    max_retries = 0

    def run(self, ctx: PhaseContext) -> BaseArtifact:
        task = ctx.task

        plan = ctx.latest_artifact("plan")
        work = ctx.latest_artifact("work")

        if plan is None or not isinstance(plan, PlanArtifact):
            raise RuntimeError("ReviewerPhase requires PlanArtifact")
        if work is None or not isinstance(work, WorkArtifact):
            raise RuntimeError("ReviewerPhase requires WorkArtifact")

        issues_found: list[str] = []
        required_followups: list[str] = []

        edited_paths = {e.path for e in work.edits}
        planned_paths = set(plan.target_files)

        # --- Plan/work alignment ---

        # Coverage: planned files not touched
        for path in sorted(planned_paths - edited_paths):
            issues_found.append(f"Planned target not edited: '{path}'")
            required_followups.append(f"Edit '{path}' or remove from plan")

        # Overreach: edits to files outside the plan
        extra = edited_paths - planned_paths
        for path in sorted(extra):
            issues_found.append(f"Overreach: edited '{path}' which was not in plan")
            required_followups.append(f"Revert or justify edit to '{path}'")

        # Writer open issues
        for issue in work.open_issues:
            issues_found.append(f"Writer issue: {issue}")

        # --- Task alignment (deterministic) ---

        # Warn if no edits were produced and a goal was stated
        if not work.edits and task.user_goal:
            issues_found.append(
                f"No edits produced — task goal may not have been addressed: "
                f"{task.user_goal!r}"
            )
            required_followups.append("Provide edits in task.context['edits']")

        # Check task constraints against writer issues (keyword match)
        all_issue_text = " ".join(work.open_issues).lower()
        for constraint in task.constraints:
            key = constraint.lower()
            if key and key in all_issue_text:
                issues_found.append(
                    f"Constraint may be unmet (keyword found in writer issues): "
                    f"{constraint!r}"
                )
                required_followups.append(f"Resolve constraint: {constraint!r}")

        # --- Approval ---
        if not issues_found:
            approval = ApprovalStatus.approved
        elif extra:
            # Overreach is a hard rejection
            approval = ApprovalStatus.rejected
        else:
            approval = ApprovalStatus.conditional

        return ReviewArtifact(
            task_id=task.task_id,
            phase=PhaseLabel.review,
            issues_found=issues_found,
            required_followups=required_followups,
            approval=approval,
        )


# ---------------------------------------------------------------------------
# Phase 4 — Verifier
# ---------------------------------------------------------------------------

class VerifierPhase:
    """Runs deterministic checks and returns a machine-readable VerificationArtifact.

    All shell commands are executed through ShellTool with DEFAULT_POLICY
    (Phase 4 approved execution path).  pytest is allowed by the default policy
    under the pattern ``pytest *``.

    Check order (targeted first, broader only on targeted failure):
    1. Each file in PlanArtifact.target_files exists on disk.
    2. Each edited file has non-empty content (read via filesystem, no shell).
    3. ``pytest --collect-only -q <edited-files>`` via ShellTool (targeted).
       Exit codes 0 (ok) and 5 (no tests collected) are both treated as passing.
    4. ``pytest --collect-only -q`` (broad) — only if targeted collection fails.
       Skipped if pytest is not on PATH (ShellTool raises ToolError).

    Escalation is required when the review rejected the work.
    """

    name = "verifier"
    max_retries = 0

    def run(self, ctx: PhaseContext) -> BaseArtifact:
        task = ctx.task
        repo_root = task.repo_path

        plan = ctx.latest_artifact("plan")
        work = ctx.latest_artifact("work")
        review = ctx.latest_artifact("review")

        if plan is None or not isinstance(plan, PlanArtifact):
            raise RuntimeError("VerifierPhase requires PlanArtifact")
        if work is None or not isinstance(work, WorkArtifact):
            raise RuntimeError("VerifierPhase requires WorkArtifact")

        shell = ShellTool(repo_root=repo_root)
        checks: list[CheckResult] = []

        # --- Check 1: target files exist ---
        for rel_path in plan.target_files:
            full = repo_root / rel_path
            exists = full.exists()
            checks.append(CheckResult(
                name=f"file_exists:{rel_path}",
                passed=exists,
                detail="" if exists else f"File not found: {full}",
            ))

        # --- Check 2: edited files are non-empty ---
        for edit in work.edits:
            full = repo_root / edit.path
            try:
                non_empty = len(full.read_text(encoding="utf-8").strip()) > 0
                detail = "" if non_empty else "File is empty after edit"
            except Exception as exc:
                non_empty = False
                detail = str(exc)
            checks.append(CheckResult(
                name=f"non_empty:{edit.path}",
                passed=non_empty,
                detail=detail,
            ))

        # --- Check 3: pytest collection via ShellTool ---
        edited_paths = [e.path for e in work.edits]
        if edited_paths:
            targeted = self._pytest_collect(shell, repo_root, edited_paths)
            checks.append(targeted)

            # Broader check only when targeted collection fails
            if not targeted.passed:
                broader = self._pytest_collect(shell, repo_root, [])
                checks.append(broader)

        # --- Determine final status ---
        all_passed = all(c.passed for c in checks)

        review_rejected = (
            review is not None
            and isinstance(review, ReviewArtifact)
            and review.approval == ApprovalStatus.rejected
        )

        if review_rejected:
            final_status = VerificationStatus.escalate
            escalation_required = True
        elif all_passed:
            final_status = VerificationStatus.passed
            escalation_required = False
        else:
            final_status = VerificationStatus.failed
            escalation_required = False

        return VerificationArtifact(
            task_id=task.task_id,
            phase=PhaseLabel.verification,
            checks=checks,
            final_status=final_status,
            escalation_required=escalation_required,
        )

    @staticmethod
    def _pytest_collect(
        shell: ShellTool, repo_root: Path, paths: list[str]
    ) -> CheckResult:
        """Run ``pytest --collect-only -q`` via the approved ShellTool path.

        Paths are relative to repo_root so the command string matches the
        ``pytest *`` policy pattern.  An empty paths list targets the repo root.
        """
        if paths:
            rel_args = " ".join(paths)
            command = f"pytest --collect-only -q {rel_args}"
            name = f"pytest_collect:{','.join(paths)}"
        else:
            command = "pytest --collect-only -q"
            name = "pytest_collect_broad"

        try:
            result = shell.run(command, cwd=repo_root)
            # Exit code 0 = ok; 5 = no tests found in targeted files (not an error).
            passed = result.exit_code in (0, 5)
            detail = (result.output + result.error).strip()[:400] if not passed else ""
            return CheckResult(name=name, passed=passed, detail=detail)
        except ToolError as exc:
            msg = str(exc)
            # pytest not on PATH → treat as skipped (not a failure)
            if "Executable not found" in msg:
                return CheckResult(
                    name=name, passed=True,
                    detail="pytest not found on PATH — check skipped",
                )
            return CheckResult(name=name, passed=False, detail=msg)


# ---------------------------------------------------------------------------
# CodePatchWorkflow
# ---------------------------------------------------------------------------

class CodePatchWorkflow(AbstractWorkflow):
    """Four-phase workflow: plan → write → review → verify.

    v0 limitation: caller must supply ``task.context["edits"]``.
    See module docstring and V0_EDITS_REQUIRED for details.

    Aborts after the first failing phase (AbstractWorkflow default).
    """

    abort_on_failure: bool = True

    def build_phases(self, task: TaskRequest) -> list[AbstractPhase]:
        return [
            PlannerPhase(),
            WriterPhase(),
            ReviewerPhase(),
            VerifierPhase(),
        ]
