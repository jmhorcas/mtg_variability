"""Classification of numeric card values.

MTG values are integers, integers plus one half (``2.5``, ``.5``) or symbolic
(``*``, ``1+*``, ``7-*``...). Halves are *not* modeled as real numbers (that
would blow up the configuration space): they are split into the integer part
and a boolean "half" flag.
"""

from __future__ import annotations

import re
from typing import NamedTuple

_NUMBER = re.compile(r"^[+-]?(\d+(?:\.\d+)?|\.\d+)$")


class SplitNumber(NamedTuple):
    integer: int
    half: bool


def split_number(raw: str) -> SplitNumber | None:
    """Split ``raw`` into integer part and half flag, or None if symbolic.

    Raises:
        ValueError: if the value has a fractional part other than ``.5``.
    """
    text = raw.strip().replace("\u2212", "-").replace("\u2013", "-")   # typographic minus

    if not _NUMBER.match(text):
        return None

    number = float(text)
    integer = int(number // 1)
    fraction = number - integer

    if fraction == 0:
        return SplitNumber(integer, False)
    if abs(fraction - 0.5) < 1e-9:
        return SplitNumber(integer, True)

    raise ValueError(f"Unsupported fractional value: {raw!r}")
