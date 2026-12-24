"""Outlier detection for numeric variation points (Strategy pattern).

A handful of real cards sit far away from the rest of the distribution
(a mana cost of {1000000}, a power of 99...). Letting them stretch the bounds
of the regular feature would inflate the configuration space and hide the
shape of the real variability. They are therefore modeled apart, as an
*alternative* feature that admits only the outlying values observed: a range
between them would bring back every value in the gap (10..1000000).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class OutlierSplit:
    """Regular range and individual outlying values of a numeric feature."""

    core_minimum: int
    core_maximum: int
    outliers: tuple[int, ...]


class OutlierPolicy(Protocol):
    """Decide whether a weighted set of integer values has outliers."""

    def split(self, weights: Mapping[int, int]) -> OutlierSplit | None: ...


class NoOutliers:
    """Policy that never reports outliers (bounds = observed min/max)."""

    def split(self, weights: Mapping[int, int]) -> OutlierSplit | None:
        return None


class GapOutlierPolicy:
    """Values beyond the first large gap are outliers (numbers of abilities).

    Quartiles do not work for these numbers: most abilities state 1 or 2, so the
    IQR is often 0, and there may be few observations. A gap is large when the
    next value is more than ``factor`` times the previous one and at least
    ``minimum_gap`` away: in 1..6, 10, 200 only 200 is an outlier. Positive and
    negative values (``-2/-2``) are looked at separately, outwards from zero.
    """

    def __init__(self, factor: float = 2.0, minimum_gap: int = 10) -> None:
        self._factor = factor
        self._minimum_gap = minimum_gap

    def split(self, weights: Mapping[int, int]) -> OutlierSplit | None:
        values = sorted(v for v, w in weights.items() if w > 0)
        high = self._limit([v for v in values if v >= 0])
        low = -self._limit([-v for v in reversed(values) if v < 0])
        core = [v for v in values if low <= v <= high]
        outliers = tuple(v for v in values if not low <= v <= high)
        return OutlierSplit(core[0], core[-1], outliers) if outliers else None

    def _limit(self, magnitudes: list[int]) -> int:
        """Last magnitude before the first large gap (0 if there are none)."""
        for value, following in zip(magnitudes, magnitudes[1:]):
            if following > self._factor * value and following - value >= self._minimum_gap:
                return value
        return magnitudes[-1] if magnitudes else 0


class FirstSplitPolicy:
    """The split of the first policy that finds outliers."""

    def __init__(self, *policies: OutlierPolicy) -> None:
        self._policies = policies

    def split(self, weights: Mapping[int, int]) -> OutlierSplit | None:
        return next((found for p in self._policies if (found := p.split(weights))), None)


class TukeyOutlierPolicy:
    """Tukey fences over the card-weighted distribution.

    A value is an outlier when it lies beyond ``Q1 - k*IQR`` or
    ``Q3 + k*IQR`` (``k=3``: "far out" values). The split is accepted only
    if the outliers carry at most ``max_share`` of the observations: if many
    cards share a "far" value it is a genuine mode of the data, not an
    outlier. With IQR = 0 no outlier is reported (the fences are undefined).
    """

    def __init__(self, k: float = 3.0, max_share: float = 0.01) -> None:
        if k <= 0 or not 0 < max_share < 1:
            raise ValueError("k must be > 0 and max_share in (0, 1).")
        self._k = k
        self._max_share = max_share

    def split(self, weights: Mapping[int, int]) -> OutlierSplit | None:
        items = sorted((v, w) for v, w in weights.items() if w > 0)
        total = sum(w for _, w in items)

        if len(items) < 3 or total == 0:
            return None

        q1 = self._quantile(items, total, 0.25)
        q3 = self._quantile(items, total, 0.75)
        if q3 == q1:
            # IQR = 0: almost every card shares one value (e.g. colorless
            # mana, almost always 0). Fences collapse and *every* other value
            # would look extreme although it is a legitimate rare variant.
            return None

        spread = self._k * (q3 - q1)
        low, high = q1 - spread, q3 + spread

        core = [v for v, _ in items if low <= v <= high]
        outliers = [(v, w) for v, w in items if not low <= v <= high]

        if not core or not outliers:
            return None

        if sum(w for _, w in outliers) / total > self._max_share:
            return None

        return OutlierSplit(
            core_minimum=min(core),
            core_maximum=max(core),
            outliers=tuple(v for v, _ in outliers),
        )

    @staticmethod
    def _quantile(items: list[tuple[int, int]], total: int, q: float) -> int:
        threshold = q * total
        seen = 0
        for value, weight in items:
            seen += weight
            if seen >= threshold:
                return value
        return items[-1][0]


def default_outlier_policy(k: float = 3.0) -> OutlierPolicy:
    """Tukey fences and, when they split nothing, the first large gap.

    In a small set two cards are already over the 1% that the fences tolerate: two mana
    values of 1000000 among 168 cards (UNH) would leave the range 0..1000000.
    """
    return FirstSplitPolicy(TukeyOutlierPolicy(k=k), GapOutlierPolicy())
