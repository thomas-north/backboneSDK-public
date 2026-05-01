from pathlib import Path

import typer

from backbonesdk.core.config import OllamaConfig
from backbonesdk.core.providers.ollama import OllamaProvider

app = typer.Typer(name="backbonesdk", help="BackboneSDK CLI — local-first agentic SDK.")


@app.callback(invoke_without_command=True)
def _root(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        typer.echo("BackboneSDK CLI — use --help to see available commands.")


@app.command()
def run(
    task_id: str = typer.Option(..., "--task-id", help="Unique task identifier."),
    repo_path: Path = typer.Option(..., "--repo-path", help="Absolute path to the target repo."),
    user_goal: str = typer.Option(..., "--user-goal", help="Natural-language description of the task."),
) -> None:
    """Submit a single code_patch task. Workflow execution wired in Phase 7."""
    typer.echo("Task submitted (workflow execution not yet implemented):")
    typer.echo(f"  task_id   : {task_id}")
    typer.echo(f"  repo_path : {repo_path}")
    typer.echo(f"  user_goal : {user_goal}")
    typer.echo("  workflow  : code_patch")
    raise typer.Exit(code=0)


@app.command()
def benchmark(
    suite_path: Path = typer.Option(
        Path("experiments/benchmark_tasks"),
        "--suite-path",
        help="Path to benchmark task directory (must contain manifest.json).",
    ),
    reports_path: Path = typer.Option(
        Path("experiments/reports"),
        "--reports-path",
        help="Directory to write run results and summary report.",
    ),
    task_ids: str = typer.Option(
        "",
        "--task-ids",
        help="Comma-separated task IDs to run (default: all).",
    ),
    buckets: str = typer.Option(
        "",
        "--buckets",
        help="Comma-separated bucket names to filter by (default: all).",
    ),
    dry_run: bool = typer.Option(
        True,
        "--dry-run/--full",
        help=(
            "Dry-run mode (default): run verifier commands only, skip model phases. "
            "Full mode requires a live Ollama instance."
        ),
    ),
    writer_model: str = typer.Option(
        "",
        "--writer-model",
        help=(
            "Override the Ollama model used by the default NL writer synthesizer and "
            "whole-fixture file selector (e.g. 'gemma4:26b'). "
            "Only applies to NL tasks; ignored for bounded tasks. "
            "When empty (default), uses the model configured in ModelConfig."
        ),
    ),
    memory_store: str = typer.Option(
        "",
        "--memory-store",
        help=(
            "Path to a JSONL file where pattern memory entries are appended after each "
            "NL task completes (e.g. 'experiments/memory/signpost_outcomes.jsonl'). "
            "The file is created on first write.  When empty (default), no entries are "
            "recorded.  Only whole_fixture NL tasks produce entries."
        ),
    ),
) -> None:
    """Run a benchmark suite and write results + summary report."""
    import json as _json

    from backbonesdk.core.benchmark.runner import BenchmarkRunner
    from backbonesdk.core.benchmark.report import generate_report

    # Accept either a directory (suite_path/manifest.json) or a direct .json path.
    if suite_path.is_file() and suite_path.suffix == ".json":
        manifest_path = suite_path
    else:
        manifest_path = suite_path / "manifest.json"
    if not manifest_path.exists():
        typer.echo(f"manifest.json not found at {manifest_path}", err=True)
        raise typer.Exit(code=1)

    resolved_writer_model = writer_model.strip() or None
    resolved_memory_store_path = memory_store.strip() or None

    _memory_store = None
    if resolved_memory_store_path:
        from backbonesdk.core.memory.signpost_memory import SignpostMemoryStore
        _memory_store = SignpostMemoryStore(Path(resolved_memory_store_path))
        typer.echo(f"Memory store: {resolved_memory_store_path}")

    runner = BenchmarkRunner(
        manifest_path=manifest_path,
        results_root=reports_path,
        dry_run=dry_run,
        writer_model=resolved_writer_model,
        memory_store=_memory_store,
    )
    if resolved_writer_model:
        typer.echo(f"Writer model override: {resolved_writer_model}")

    typer.echo(f"Loading manifest: {manifest_path}")
    typer.echo(f"Run ID: {runner.run_id}")
    typer.echo(f"Tasks in manifest: {len(runner.manifest.tasks)}")
    typer.echo(f"Mode: {'dry-run (verifier only)' if dry_run else 'full workflow'}")

    selected_ids = [t.strip() for t in task_ids.split(",") if t.strip()] or None
    selected_buckets = [b.strip() for b in buckets.split(",") if b.strip()] or None

    results = runner.run(task_ids=selected_ids, buckets=selected_buckets)

    run_dir = reports_path / runner.run_id
    summary = generate_report(
        results=results,
        run_id=runner.run_id,
        run_dir=run_dir,
        manifest_description=runner.manifest.description,
    )

    typer.echo(f"\nResults written to: {run_dir}")
    typer.echo(f"  summary.json : {run_dir / 'summary.json'}")
    typer.echo(f"  summary.md   : {run_dir / 'summary.md'}")
    typer.echo(f"\nSummary:")
    typer.echo(f"  Total : {summary.total_tasks}")
    typer.echo(f"  Passed: {summary.passed}")
    typer.echo(f"  Failed: {summary.failed}")
    typer.echo(f"  Skip  : {summary.skipped}")
    typer.echo(f"  Error : {summary.error}")
    typer.echo(f"  Rate  : {summary.pass_rate:.1%}")

    if _memory_store is not None:
        mem_summary = _memory_store.summary()
        typer.echo(f"\nPattern memory: {resolved_memory_store_path}")
        typer.echo(f"  Entries recorded: {mem_summary['entry_count']}")
        if mem_summary["per_signpost"]:
            typer.echo("  Signpost hit rates (selection accuracy):")
            for name, stats in sorted(
                mem_summary["per_signpost"].items(),
                key=lambda kv: -kv[1]["hit_rate"],
            ):
                bar = "█" * int(stats["hit_rate"] * 10) + "░" * (10 - int(stats["hit_rate"] * 10))
                typer.echo(
                    f"    {name:<28} {bar}  {stats['hit_rate']:.0%}  ({stats['samples']} samples)"
                )

    raise typer.Exit(code=0 if summary.failed == 0 and summary.error == 0 else 1)


@app.command(name="memory-summary")
def memory_summary(
    store_path: Path = typer.Option(
        Path("experiments/memory/signpost_outcomes.jsonl"),
        "--store-path",
        help="Path to the pattern memory JSONL store.",
    ),
    workflow_type: str = typer.Option(
        "code_patch",
        "--workflow",
        help="Workflow type to filter entries by (default: code_patch).",
    ),
    min_samples: int = typer.Option(
        3,
        "--min-samples",
        help="Minimum samples required before a signpost adjustment is reported.",
    ),
) -> None:
    """Inspect the pattern memory store and show signpost hit rates."""
    import json as _json

    from backbonesdk.core.memory.signpost_memory import SignpostMemoryStore

    store = SignpostMemoryStore(store_path)
    if not store_path.exists():
        typer.echo(f"No memory store found at {store_path}", err=True)
        typer.echo("Run a full benchmark with --memory-store to populate it.")
        raise typer.Exit(code=1)

    entries = store.load()
    workflow_entries = [e for e in entries if e.workflow_type == workflow_type]
    mem_summary = store.summary()
    adjustments = store.score_adjustments(workflow_type, min_samples=min_samples)

    typer.echo(f"Pattern memory store: {store_path}")
    typer.echo(f"  Total entries  : {len(entries)}")
    typer.echo(f"  Workflow filter: {workflow_type} ({len(workflow_entries)} entries)")

    if not workflow_entries:
        typer.echo("\nNo entries for this workflow type yet.")
        raise typer.Exit(code=0)

    typer.echo(f"\nSignpost performance ({workflow_type}):")
    typer.echo(f"  {'Signpost':<28} {'Hit rate':>9}  {'Samples':>7}  {'Boost adj':>10}  Notes")
    typer.echo("  " + "-" * 72)

    per = mem_summary.get("per_signpost", {})
    all_names = sorted(per.keys(), key=lambda n: -per[n]["hit_rate"])
    for name in all_names:
        stats = per[name]
        adj = adjustments.get(name)
        adj_str = f"×{adj:.2f}" if adj is not None else f"(need ≥{min_samples})"
        note = ""
        if adj is not None:
            if adj > 1.1:
                note = "↑ boost"
            elif adj < 0.9:
                note = "↓ dampened"
        bar = "█" * int(stats["hit_rate"] * 10) + "░" * (10 - int(stats["hit_rate"] * 10))
        typer.echo(
            f"  {name:<28} {bar}  {stats['hit_rate']:>6.0%}  {stats['samples']:>7}  "
            f"{adj_str:>10}  {note}"
        )

    if adjustments:
        typer.echo(f"\nBoost adjustments active for {len(adjustments)} signpost(s).")
        typer.echo("Pass --memory-store to a benchmark run to apply these during candidate selection.")
    else:
        typer.echo(f"\nNo adjustments yet (need ≥{min_samples} samples per signpost).")

    raise typer.Exit(code=0)


@app.command()
def check(
    base_url: str = typer.Option("http://localhost:11434", "--base-url", help="Ollama base URL."),
    model: str = typer.Option(
        "",
        "--model",
        help=(
            "If provided, verify this model is available in the local Ollama library. "
            "Requires Ollama to be reachable."
        ),
    ),
) -> None:
    """Validate Ollama connectivity. Optionally verify a specific model is available."""
    config = OllamaConfig(base_url=base_url)
    provider = OllamaProvider(config)
    typer.echo(f"Checking Ollama at {base_url} ...")
    if not provider.health_check():
        typer.echo("  status: UNREACHABLE — is Ollama running?", err=True)
        raise typer.Exit(code=1)

    typer.echo("  status: reachable")
    typer.echo(f"  supports_structured: {provider.capabilities().supports_structured}")

    if model:
        available = provider.model_available(model)
        typer.echo(f"  model '{model}': {'available' if available else 'NOT found in library'}")
        if not available:
            raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
