"""Benchmark harness for Phase 11.

Public surface:
  BenchmarkTask, BenchmarkManifest  — task schema and manifest container
  BenchmarkResult, BenchmarkSummary — result and aggregate types
  BenchmarkRunner                   — loads manifest, executes tasks, writes results
  generate_report                   — comparison and Markdown summary generation
"""

from backbonesdk.core.benchmark.schema import (
    BenchmarkManifest,
    BenchmarkResult,
    BenchmarkSummary,
    BenchmarkTask,
    BoundedContext,
    NLContext,
    TaskProvenance,
    TaskBucket,
    TaskOutcome,
)
from backbonesdk.core.benchmark.runner import BenchmarkRunner
from backbonesdk.core.benchmark.report import generate_report

__all__ = [
    "BenchmarkManifest",
    "BenchmarkResult",
    "BenchmarkRunner",
    "BenchmarkSummary",
    "BenchmarkTask",
    "BoundedContext",
    "NLContext",
    "TaskProvenance",
    "TaskBucket",
    "TaskOutcome",
    "generate_report",
]
