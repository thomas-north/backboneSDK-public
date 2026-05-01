# Architecture Notes

Milestone 1A is intentionally bounded and local-first.

## Current Contract

- The `code_patch` workflow is planner → writer → reviewer → verifier.
- The writer consumes caller-supplied edits from `task.context["edits"]`.
- The verifier performs deterministic checks and approved shell-based validation.
- Routing is rule-first and records route reasoning.
- Artifact types are typed Pydantic models shared across phases.

## Operational Assumptions

- Ollama is the default live provider target.
- Benchmark dry-run mode does not require Ollama.
- The local venv is the supported first-run path for this repo.

## Known Limits

- No general natural-language code synthesis in v0.
- No UI, dashboard, remote deployment, or multi-tenant system in Milestone 1A.
- Escalation exists, but the remote path is not the focus of this milestone.

## Handoff Summary

If you are a new agent, start with:
1. `README.md` for setup and commands
2. `docs/milestone-1a-plan.md` for the strict execution contract
3. `docs/benchmark-spec.md` for benchmark run semantics

Then use the verified local suite:

```bash
.venv/bin/python -m pytest tests/unit tests/integration tests/e2e
```
