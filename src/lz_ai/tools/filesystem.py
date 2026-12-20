"""Read-only filesystem tools constrained to an authorized workspace."""
from __future__ import annotations

import os
from pathlib import Path

from lz_ai.workspace import Workspace, WorkspaceError

DEFAULT_MAX_BYTES = 1_000_000
DEFAULT_MAX_ENTRIES = 500
IGNORED_DIRECTORIES = {
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
}


def list_workspace_files(
    workspace: Workspace,
    relative_path: str | Path = ".",
    *,
    max_entries: int = DEFAULT_MAX_ENTRIES,
) -> list[str]:
    """Return relative file paths without following symlinks or entering dependency folders."""
    if max_entries < 1:
        raise ValueError("max_entries must be at least 1")

    start = workspace.resolve(relative_path)
    if not start.exists() or not start.is_dir():
        raise WorkspaceError(f"Not a directory inside workspace: {relative_path}")

    results: list[str] = []
    for current, dirs, files in os.walk(start, topdown=True, followlinks=False):
        current_path = Path(current)
        dirs[:] = [
            name for name in dirs
            if name not in IGNORED_DIRECTORIES
            and not (current_path / name).is_symlink()
        ]
        for name in files:
            candidate = current_path / name
            if candidate.is_symlink() or not candidate.is_file():
                continue
            results.append(candidate.relative_to(workspace.root).as_posix())
            if len(results) >= max_entries:
                return sorted(results, key=str.lower)
    return sorted(results, key=str.lower)


def read_workspace_text(
    workspace: Workspace,
    relative_path: str | Path,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> str:
    """Read a UTF-8 text file inside the workspace, enforcing a byte limit."""
    if max_bytes < 1:
        raise ValueError("max_bytes must be at least 1")

    target = workspace.resolve(relative_path)
    if target.is_symlink() or not target.is_file():
        raise WorkspaceError(f"Not a regular file inside workspace: {relative_path}")

    size = target.stat().st_size
    if size > max_bytes:
        raise WorkspaceError(
            f"File is {size} bytes; limit is {max_bytes} bytes. "
            "Use a larger explicit limit or process the file in chunks."
        )

    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise WorkspaceError(f"File is not valid UTF-8 text: {relative_path}") from exc
    except OSError as exc:
        raise WorkspaceError(f"Cannot read file: {relative_path}") from exc
