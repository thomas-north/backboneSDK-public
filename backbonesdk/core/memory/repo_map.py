"""Repo map — lightweight repository structure summary.

Reads only filesystem metadata (path, size, mtime).  Never reads file contents.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from backbonesdk.core.tools.base import ToolError


@dataclass(frozen=True)
class RepoFileEntry:
    """Lightweight metadata for one file in the repository.

    Attributes
    ----------
    path:
        Path relative to the repo root (POSIX separators).
    size_bytes:
        File size in bytes at scan time.
    modified_ts:
        Last-modified timestamp (seconds since epoch) at scan time.
    """

    path: str
    size_bytes: int
    modified_ts: float


@dataclass
class RepoMap:
    """Snapshot of a repository's file structure.

    Attributes
    ----------
    repo_root:
        Absolute path to the repository root.
    entries:
        One RepoFileEntry per file discovered during the scan.
    """

    repo_root: Path
    entries: list[RepoFileEntry] = field(default_factory=list)

    def paths(self) -> list[str]:
        """Return all relative file paths in the map."""
        return [e.path for e in self.entries]

    def get(self, rel_path: str) -> RepoFileEntry | None:
        """Look up a single entry by relative path."""
        for e in self.entries:
            if e.path == rel_path:
                return e
        return None

    def filter_by_suffix(self, *suffixes: str) -> list[RepoFileEntry]:
        """Return entries whose path ends with one of the given suffixes."""
        return [e for e in self.entries if any(e.path.endswith(s) for s in suffixes)]


def build_repo_map(
    repo_root: Path,
    *,
    include_suffixes: tuple[str, ...] | None = None,
    max_entries: int = 500,
) -> RepoMap:
    """Scan repo_root and return a RepoMap with lightweight file metadata.

    Parameters
    ----------
    repo_root:
        Directory to scan.  Must exist.
    include_suffixes:
        If provided, only files whose names end with one of these suffixes
        are included (e.g. ``(".py", ".md")``).  None = include all files.
    max_entries:
        Hard cap on the number of entries returned to keep the map small.

    File contents are never read.
    """
    repo_root = repo_root.resolve()
    if not repo_root.is_dir():
        raise ToolError(f"repo_root is not a directory: {repo_root}")

    entries: list[RepoFileEntry] = []

    for dirpath, dirnames, filenames in os.walk(repo_root):
        # Skip hidden and cache directories to keep the map lightweight.
        dirnames[:] = sorted(
            d for d in dirnames
            if not d.startswith(".") and d not in ("__pycache__", "node_modules")
        )
        for filename in sorted(filenames):
            if include_suffixes and not any(
                filename.endswith(s) for s in include_suffixes
            ):
                continue

            full = Path(dirpath) / filename
            try:
                stat = full.stat()
            except OSError:
                continue

            rel = full.relative_to(repo_root).as_posix()
            entries.append(RepoFileEntry(
                path=rel,
                size_bytes=stat.st_size,
                modified_ts=stat.st_mtime,
            ))

            if len(entries) >= max_entries:
                return RepoMap(repo_root=repo_root, entries=entries)

    return RepoMap(repo_root=repo_root, entries=entries)
