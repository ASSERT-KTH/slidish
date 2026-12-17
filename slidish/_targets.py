"""Expand a CLI path (file, directory, ``-``) into the HTML files to scan."""

from __future__ import annotations

from pathlib import Path

__all__ = ["expand_targets"]

_EXTS = {".html", ".htm"}
_SKIP_DIRS = {
    ".git", ".hg", ".svn", ".tox", ".venv", "venv", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "build",
}  # fmt: skip


def expand_targets(path: str, exclude: frozenset[str] = frozenset()) -> list[str]:
    if path == "-":
        return ["-"]
    p = Path(path)
    if not p.is_dir():
        return [path]
    skip = _SKIP_DIRS | exclude
    return sorted(
        str(f)
        for f in p.rglob("*")
        if f.is_file()
        and f.suffix.lower() in _EXTS
        and not any(part in skip for part in f.relative_to(p).parts[:-1])
    )
