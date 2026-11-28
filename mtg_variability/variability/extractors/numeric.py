"""Extractor for plain numeric card attributes (e.g. mana value)."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Sequence

from mtg_variability.variability.extractors.base import BaseVariationExtractor
from mtg_variability.variability.models import (
    VariabilityCategory,
    VariantSpec,
    VariationPointSpec,
    VariationStatistics,
)
from mtg_variability.variability.numbers import split_number
from mtg_variability.variability.protocols import CardRecord


class NumericExtractor(BaseVariationExtractor):
    """Discover the observed numeric range of a single attribute.

    Values are reduced to their integer part (``"3.0"`` -> ``3``). Half values
    (``"0.5"``, half mana in Un-sets) are flagged with ``half_values`` rather
    than stored as reals. Non-numeric values are special values.
    """

    def __init__(
        self,
        attribute: str,
        *,
        point_name: str | None = None,
        example_attribute: str = "name",
        max_examples: int = 3,
        category: VariabilityCategory | str = VariabilityCategory.FUNCTIONAL,
    ) -> None:
        if not attribute.strip():
            raise ValueError("Attribute name cannot be empty.")
        if max_examples < 0:
            raise ValueError("max_examples cannot be negative.")

        self._attribute = attribute.strip()
        self._point_name = (point_name or attribute).strip()
        self._example_attribute = example_attribute
        self._max_examples = max_examples
        self._category = VariabilityCategory(category)

    @property
    def name(self) -> str:
        return f"numeric:{self._attribute}"

    def _extract(
        self,
        records: Sequence[CardRecord],
    ) -> Sequence[VariationPointSpec]:
        counts: Counter[int] = Counter()
        examples: dict[int, list[str]] = defaultdict(list)
        has_half = False
        special: set[str] = set()
        missing = 0

        for record in records:
            raw = self._get_normalized_value(record, self._attribute)

            if not raw:
                missing += 1
                continue

            try:
                split = split_number(raw)
            except ValueError:
                split = None

            if split is None:
                special.add(raw)
                continue

            number = split.integer
            has_half = has_half or split.half
            counts[number] += 1
            example = self._get_normalized_value(
                record, self._example_attribute
            )

            if (
                example
                and example not in examples[number]
                and len(examples[number]) < self._max_examples
            ):
                examples[number].append(example)

        if not counts and not special:
            return ()

        variants = tuple(
            VariantSpec(
                name=str(number),
                occurrences=count,
                examples=tuple(examples[number]),
            )
            for number, count in sorted(counts.items())
        )

        statistics = VariationStatistics(
            numeric_minimum=min(counts) if counts else None,
            numeric_maximum=max(counts) if counts else None,
            special_values=tuple(sorted(special)),
            half_values=True if has_half else None,
        )

        return (
            VariationPointSpec(
                name=self._point_name,
                source_attributes=(self._attribute,),
                variants=variants,
                total_observations=len(records),
                missing_observations=missing,
                category=self._category,
                statistics=statistics,
            ),
        )
