"""Signpost registry — maps workflow types to their context hunter signpost sets.

The registry is the lookup table that lets the context hunter use
workflow-specific heuristics rather than a single global signpost set.

Usage
-----
The module ships a default registry instance (``_default_registry``) populated
with built-in signpost sets for each known workflow type.  The public entry
point for callers is ``get_signposts``:

    from backbonesdk.core.signpost_registry import get_signposts
    signposts = get_signposts(WorkflowType.code_patch)
    window = hunt_context_window(goal, candidates, signposts=signposts)

Custom registries can be built with ``SignpostRegistry`` for testing or for
workflow packs that need isolated signpost namespaces.

Factory
-------
``SignpostRegistry.from_fail_to_pass`` converts a list of SWE-bench-style
FAIL_TO_PASS test identifiers into high-boost ``ContextSignpost`` objects.
This is the zero-cost integration point for external benchmark metadata: test
file names and member names are a near-perfect proxy for the source modules
that need to change.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Sequence

from backbonesdk.core.context_hunter import ContextSignpost, default_code_signposts
from backbonesdk.core.enums import WorkflowType

if TYPE_CHECKING:
    from backbonesdk.core.memory.signpost_memory import SignpostMemoryStore

# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

class SignpostRegistry:
    """Maps workflow type keys to their context hunter signpost sets.

    Keys are normalised to plain strings so callers can use either
    ``WorkflowType`` enum values or raw string identifiers.
    """

    def __init__(self) -> None:
        self._sets: dict[str, list[ContextSignpost]] = {}

    def register(
        self,
        workflow_type: str | WorkflowType,
        signposts: Sequence[ContextSignpost],
    ) -> None:
        """Register a signpost set for *workflow_type*, replacing any prior set."""
        key = _to_key(workflow_type)
        self._sets[key] = list(signposts)

    def get(
        self,
        workflow_type: str | WorkflowType | None,
    ) -> list[ContextSignpost]:
        """Return the registered signpost set for *workflow_type*.

        Falls back to ``default_code_signposts()`` when *workflow_type* is
        ``None`` or has no registered set.
        """
        if workflow_type is None:
            return default_code_signposts()
        key = _to_key(workflow_type)
        return list(self._sets.get(key, default_code_signposts()))

    @staticmethod
    def from_fail_to_pass(tests: Sequence[str]) -> list[ContextSignpost]:
        """Derive context signposts from FAIL_TO_PASS test identifiers.

        Each identifier is expected to be of the form:
            ``path/to/test_module.py::TestClass::test_method``
        or the shorter:
            ``path/to/test_module.py::test_method``

        The factory strips the ``test_`` / ``Test`` prefix from the file stem
        and member names to extract likely *source module* tokens, then wraps
        them in two ``ContextSignpost`` objects:

        - ``fail_to_pass_module`` (boost=10.0) — derived from test file stems.
          A high boost causes the context hunter to strongly prefer files whose
          paths contain matching tokens (e.g. ``saferepr`` from
          ``test_saferepr.py``).
        - ``fail_to_pass_member`` (boost=5.0) — derived from class/method names.
          Adds secondary signal for symbols referenced in the failing tests.

        The returned list is designed to be merged with workflow signposts via
        list concatenation before passing to ``hunt_context_window``.

        Returns an empty list when *tests* is empty.
        """
        module_terms: set[str] = set()
        member_terms: set[str] = set()

        for test_id in tests:
            parts = test_id.split("::")
            if not parts:
                continue

            # --- module terms: from the file path component ---
            path_part = parts[0]
            stem = path_part.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
            if stem.endswith(".py"):
                stem = stem[:-3]
            for token in _split_identifier(_strip_test_prefix(stem)):
                if len(token) >= 2:
                    module_terms.add(token)

            # --- member terms: from class and method name components ---
            for member in parts[1:]:
                for token in _split_identifier(_strip_test_prefix(member)):
                    if len(token) >= 2:
                        member_terms.add(token)

        signposts: list[ContextSignpost] = []
        if module_terms:
            # goal_terms combines module and member tokens so the signpost activates
            # when the goal mentions *any* related symbol — not just the exact module
            # name. This matters because task goals are typically "fix the repr
            # handling bug", not "fix the saferepr module".
            activation_terms = sorted(module_terms | member_terms)
            signposts.append(
                ContextSignpost(
                    name="fail_to_pass_module",
                    description=(
                        "Source modules derived from FAIL_TO_PASS test file stems. "
                        "High boost — dominates over generic workflow signposts."
                    ),
                    path_terms=sorted(module_terms),
                    goal_terms=activation_terms,
                    boost=10.0,
                )
            )
        if member_terms:
            signposts.append(
                ContextSignpost(
                    name="fail_to_pass_member",
                    description=(
                        "Source symbols derived from FAIL_TO_PASS class/method names."
                    ),
                    path_terms=sorted(member_terms),
                    goal_terms=sorted(member_terms),
                    boost=5.0,
                )
            )
        return signposts


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

# Splits at CamelCase boundaries: lowercase→uppercase and UPPER→Titlecase transitions.
# e.g. "SafeRepr" → ["Safe", "Repr"], "HTTPSHandler" → ["HTTP", "S", "Handler"]
_CAMEL_BOUNDARY_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def _to_key(workflow_type: str | WorkflowType) -> str:
    return workflow_type.value if isinstance(workflow_type, WorkflowType) else workflow_type


def _strip_test_prefix(name: str) -> str:
    """Remove a leading ``test_`` or ``Test`` prefix from an identifier."""
    if name.startswith("test_"):
        return name[5:]
    if name.startswith("Test"):
        return name[4:]
    return name


def _split_identifier(name: str) -> list[str]:
    """Split a snake_case or CamelCase identifier into lowercase tokens.

    Examples
    --------
    ``"safe_repr"``   → ``["safe", "repr"]``
    ``"SafeRepr"``    → ``["safe", "repr"]``
    ``"saferepr"``    → ``["saferepr"]``
    ``"test_broken_getattribute"`` → ``["test", "broken", "getattribute"]``
    """
    tokens: list[str] = []
    for snake_part in name.split("_"):
        if not snake_part:
            continue
        for camel_part in _CAMEL_BOUNDARY_RE.split(snake_part):
            if camel_part:
                tokens.append(camel_part.lower())
    return tokens


# ---------------------------------------------------------------------------
# Built-in signpost sets
# ---------------------------------------------------------------------------

def _build_document_extract_signposts() -> list[ContextSignpost]:
    """Signposts tuned for document extraction and multi-worker decomposition workflows."""
    return [
        ContextSignpost(
            name="extraction",
            description="Field extraction, parsing, or structured output work.",
            goal_terms=[
                "extract", "extraction", "parse", "parser", "field",
                "fields", "schema", "structure", "pattern", "match",
            ],
            path_terms=[
                "extract", "extraction", "parser", "schema", "field",
                "pattern", "reader", "loader",
            ],
            boost=4.0,
        ),
        ContextSignpost(
            name="document",
            description="Document loading, reading, or format handling.",
            goal_terms=[
                "document", "doc", "pdf", "text", "content",
                "page", "pages", "section", "chunk",
            ],
            path_terms=[
                "document", "doc", "pdf", "text", "loader", "reader",
                "chunk", "page", "section",
            ],
            boost=3.5,
        ),
        ContextSignpost(
            name="transform",
            description="Data transformation, normalization, or output formatting.",
            goal_terms=[
                "transform", "normalize", "format", "convert", "output",
                "render", "serialize", "deserialize",
            ],
            path_terms=[
                "transform", "normalize", "format", "convert", "output",
                "render", "serialize",
            ],
            boost=3.0,
        ),
        ContextSignpost(
            name="matrix_worker",
            description="Worker coordination, lane reporting, or matrix orchestration.",
            goal_terms=[
                "worker", "lane", "axis", "report", "coordinate",
                "matrix", "decompose", "aggregate",
            ],
            path_terms=[
                "worker", "lane", "axis", "report", "matrix",
                "coordinator", "aggregator",
            ],
            boost=3.0,
        ),
    ]


# ---------------------------------------------------------------------------
# Default registry — populated at module load time
# ---------------------------------------------------------------------------

_default_registry = SignpostRegistry()
_default_registry.register(WorkflowType.code_patch, default_code_signposts())
_default_registry.register("document_extract", _build_document_extract_signposts())


def get_signposts(
    workflow_type: str | WorkflowType | None = None,
    *,
    registry: SignpostRegistry | None = None,
    memory_store: "SignpostMemoryStore | None" = None,
    min_samples: int = 3,
) -> list[ContextSignpost]:
    """Return the signpost set for *workflow_type* from *registry*.

    Uses the module-level default registry when *registry* is ``None``.
    Falls back to ``default_code_signposts()`` for unknown or ``None``
    workflow types.

    When *memory_store* is provided, signpost boost values are adjusted
    using historical selection accuracy from the pattern memory store.
    Only signposts with at least *min_samples* qualifying entries receive
    an adjusted multiplier; others remain at their registered boost.

    The adjustment formula is::

        hit_rate   = hits / total_active   (for this workflow type)
        multiplier = 0.5 + hit_rate        # range [0.5, 1.5]

    A multiplier of 1.0 means 50% historical selection accuracy (neutral).
    Signposts that reliably find the right files get up to ×1.5 boost;
    unreliable signposts are dampened to as low as ×0.5.
    """
    r = registry if registry is not None else _default_registry
    signposts = r.get(workflow_type)

    if memory_store is not None:
        workflow_key = _to_key(workflow_type) if workflow_type is not None else ""
        adjustments = memory_store.score_adjustments(workflow_key, min_samples=min_samples)
        if adjustments:
            signposts = [
                sp.model_copy(update={"boost": sp.boost * adjustments.get(sp.name, 1.0)})
                for sp in signposts
            ]

    return signposts
