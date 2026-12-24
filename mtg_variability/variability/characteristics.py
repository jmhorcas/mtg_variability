"""Which card types have each general characteristic of a card?

A variation point says that some card of the expansion has, for instance, a mana cost or
triggered abilities, but not on which kinds of card. Here the cards are grouped by their
combination of card types and every extractor is asked about each group, so that a
characteristic is present under exactly the same conditions as in the specification.

Only the general characteristics are recorded (mana cost, colors, static abilities...),
not each keyword or pattern: those are on few cards, and their card types would describe
those cards instead of the expansion.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import replace

from mtg_variability.variability.extractors.text_rules import POINT_NAME as TEXT_RULES
from mtg_variability.variability.extractors.type_system import TypeSystemExtractor
from mtg_variability.variability.models import VariabilityCategory, VariationPointSpec
from mtg_variability.variability.protocols import CardRecord, VariationExtractor

Combination = tuple[str, ...]


def characteristics_by_card_types(
    records: Sequence[CardRecord], extractors: Iterable[VariationExtractor], types: TypeSystemExtractor
) -> dict[str, tuple[Combination, ...]]:
    """Characteristic -> combinations of card types with some card that has it."""
    groups: dict[Combination, list[CardRecord]] = defaultdict(list)
    for record in records:
        groups[types.card_types(record)].append(record)

    others = [e for e in extractors if e is not types]
    found: dict[str, list[Combination]] = defaultdict(list)
    for combination, cards in sorted(groups.items()):
        # With an empty card, a value shared by the whole group is not left out as constant.
        for point in (p for e in others for p in e.extract([*cards, {}])):
            if point.category is not VariabilityCategory.FUNCTIONAL:
                continue
            for name in [c.name for c in point.child_points] if point.name == TEXT_RULES else [point.name]:
                found[name].append(combination)
    return {name: tuple(combinations) for name, combinations in found.items()}


def add_characteristics(
    points: Iterable[VariationPointSpec], records: Sequence[CardRecord], extractors: Iterable[VariationExtractor]
) -> tuple[VariationPointSpec, ...]:
    """The same variation points, with the characteristics noted in ``card_types``."""
    points, extractors = tuple(points), tuple(extractors)
    types = next((e for e in extractors if isinstance(e, TypeSystemExtractor)), None)
    if types is None or not any(c.name == "card_types" for p in points for c in p.child_points):
        return points

    found = characteristics_by_card_types(records, extractors, types)

    def noted(point: VariationPointSpec) -> VariationPointSpec:
        if point.name != "card_types":
            return point
        return replace(point, statistics=replace(point.statistics, characteristics=found))

    return tuple(replace(p, child_points=tuple(map(noted, p.child_points))) for p in points)
