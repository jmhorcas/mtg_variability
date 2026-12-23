"""How much of a phase is done, for the messages on screen: ``(21/144, 14%)``."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import TypeVar

T = TypeVar("T")


def progress(done: int, total: int) -> str:
    """``(21/144, 14%)``; rounded down, so 100% only appears when everything is done."""
    return f"({done}/{total}, {100 * done // total if total else 100}%)"


def tracked(items: Sequence[T], label: str, log: Callable[[str], None], step: int = 10) -> Iterator[T]:
    """Yield the items and report about every ``step`` percent, once the item has been processed."""
    total, reported = len(items), 0
    for done, item in enumerate(items, start=1):
        yield item
        percent = 100 * done // total
        if percent >= reported + step or done == total:
            reported = percent
            log(f"{progress(done, total)} {label}")
