"""Timing reports (CSV) built on top of :class:`Timer`."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from mtg_variability.utils.timer import Timer

FIELDS = ("phase", "scope", "step", "seconds", "details")


class TimingReport:
    """Collect elapsed times measured with :class:`Timer` and write a CSV."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    @contextmanager
    def measure(
        self, phase: str, scope: str, step: str, **details: Any
    ) -> Iterator[Timer]:
        """Time a block; the row is stored even if the block raises."""
        timer = Timer(message=f"{phase}/{scope}/{step}", logger=None)
        try:
            with timer:
                yield timer
        finally:
            self.rows.append(
                {
                    "phase": phase,
                    "scope": scope,
                    "step": step,
                    "seconds": round(timer.elapsed_time, 6),
                    "details": ";".join(f"{k}={v}" for k, v in details.items()),
                }
            )

    def total(self, phase: str, step: str | None = None) -> float:
        return sum(
            r["seconds"]
            for r in self.rows
            if r["phase"] == phase and (step is None or r["step"] == step)
        )

    def write_csv(self, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(self.rows)
        return path
