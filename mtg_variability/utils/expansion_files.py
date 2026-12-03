"""Naming of per-expansion files so that Phase 1 order is preserved.

Phase 1 writes ``0001-LEA-Limited Edition Alpha.csv`` (chronological order
of the expansion catalog). Phases 2 and 3 keep that index as a prefix:
``0001-LEA.json`` and ``0001-LEA.uvl``, so that sorting file names sorts
expansions in release order. Files without prefix are still accepted.
"""

from __future__ import annotations

import re
from pathlib import Path

_PREFIXED = re.compile(r"^(\d{4})-(.+)$")


def indexed_name(index: int | None, code: str, extension: str) -> str:
    """``(1, 'LEA', 'json')`` -> ``0001-LEA.json`` (no prefix if no index)."""
    if not code or Path(code).name != code:
        raise ValueError(f"Invalid expansion code: {code!r}")
    prefix = f"{index:04d}-" if index is not None else ""
    return f"{prefix}{code}.{extension.lstrip('.')}"


def split_stem(stem: str) -> tuple[int | None, str]:
    """``'0001-LEA'`` -> ``(1, 'LEA')``; ``'LEA'`` -> ``(None, 'LEA')``."""
    match = _PREFIXED.match(stem)
    return (int(match.group(1)), match.group(2)) if match else (None, stem)


def index_of_csv(path: Path) -> int | None:
    """Index prefix of a Phase 1 CSV (``0001-LEA-Limited Edition Alpha.csv``)."""
    match = re.match(r"^(\d{4})-", Path(path).name)
    return int(match.group(1)) if match else None


def find_prefixed(directory: Path, code: str, extension: str) -> Path | None:
    """Locate ``NNNN-CODE.ext`` (or ``CODE.ext``) inside ``directory``."""
    matches = sorted(Path(directory).glob(f"????-{code}.{extension}"))
    if matches:
        return matches[0]
    plain = Path(directory) / f"{code}.{extension}"
    return plain if plain.is_file() else None


def prune_stale(directory: Path, extension: str, keep: set[str]) -> list[str]:
    """Delete ``*.extension`` files of ``directory`` that were not just produced.

    After the expansion list changes (another data source, new sets) old files
    would otherwise stay next to the new ones and be loaded as if current.
    """
    removed = []
    for path in sorted(Path(directory).glob(f"*.{extension.lstrip('.')}")):
        if path.name not in keep:
            path.unlink()
            removed.append(path.name)
    return removed
