"""Extractor for the variability of rules text (abilities)."""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from collections.abc import Sequence

from mtg_variability.utils.faces import full_type_line, lacks_face_separator
from mtg_variability.variability.extractors.base import BaseVariationExtractor
from mtg_variability.variability.models import (
    VariabilityCategory,
    VariantSpec,
    VariationPointSpec,
    VariationStatistics,
)
from mtg_variability.variability.protocols import CardRecord
from mtg_variability.variability.text_rules.classifier import (
    CATEGORIES,
    GROUPS,
    TextProfile,
    TextRuleClassifier,
)
from mtg_variability.variability.text_rules.quantities import (
    Numbers,
    card_value,
)

logger = logging.getLogger(__name__)

POINT_NAME = "text_rules"


class TextRulesExtractor(BaseVariationExtractor):
    """Discover ability categories and their patterns (Comprehensive Rules 113).

    Produces one hierarchical point ``text_rules``::

        text_rules
          keyword_abilities           multi-valued (rule 702)
          ability_words               multi-valued (rule 207.2c)
          mana_symbols                colors of the mana symbols, part of the color identity (903.4)
          triggered_abilities         optional, with
            triggered_abilities_count   number of such abilities in a card
            trigger_condition           multi-valued patterns
            triggered_effect            multi-valued patterns
          activated_abilities / static_abilities / replacement_effects /
          spell_abilities             analogous

    A variant that states a number in some card has one numeric child point per
    measure (``value``: Scry 2; ``mana_value``: Ward {2}; ``power_modifier`` and
    ``toughness_modifier``: +2/-1). Its missing observations are the cards that
    have the ability without that fixed number (``Scry X``).

    The statistics of ``text_rules`` hold the most abilities and the most patterns
    of a single card: the cardinality of each group says nothing about their total.

    A category is optional when some card lacks it; counts and pattern groups
    only describe the cards that have the category.
    """

    def __init__(
        self,
        classifier: TextRuleClassifier,
        *,
        text_attribute: str = "text",
        name_attribute: str = "name",
        max_examples: int = 3,
    ) -> None:
        self._classifier = classifier
        self._text_attribute = text_attribute
        self._name_attribute = name_attribute
        self._max_examples = max_examples

    @property
    def name(self) -> str:
        return POINT_NAME

    def _extract(self, records: Sequence[CardRecord]) -> Sequence[VariationPointSpec]:
        total = len(records)
        profiles: list[tuple[str, TextProfile]] = []
        without_text = 0

        for record in records:
            text = self._get_normalized_value(record, self._text_attribute)
            card = self._get_normalized_value(record, self._name_attribute)

            if not text:
                without_text += 1
                continue

            profiles.append(
                (
                    card,
                    self._classifier.classify(text, card, full_type_line(record)),
                )
            )

        if not profiles:
            return ()

        unseparated = sum(map(lacks_face_separator, records))
        if unseparated:
            logger.warning(
                "%d multi-face cards have no separator between their faces: all their text is read with the "
                "type of the front face. Run 'python phase1_download.py --rebuild'.", unseparated,
            )

        children: list[VariationPointSpec] = []

        for point, getter in (
            ("keyword_abilities", lambda p: (p.keywords, p.keyword_values)),
            ("ability_words", lambda p: (p.ability_words, {})),
            ("mana_symbols", lambda p: (p.mana_colors, {})),
        ):
            child = self._multi(point, [(c, *getter(p)) for c, p in profiles], total)
            if child is not None:
                children.append(child)

        for category in CATEGORIES:
            child = self._category(category, profiles, total)
            if child is not None:
                children.append(child)

        if not children:
            return ()

        return (
            VariationPointSpec(
                name=POINT_NAME,
                source_attributes=(self._text_attribute,),
                child_points=tuple(children),
                total_observations=total,
                missing_observations=without_text,
                category=VariabilityCategory.FUNCTIONAL,
                statistics=VariationStatistics(
                    maximum_abilities=max(p.ability_total for _, p in profiles),
                    maximum_patterns=max(p.pattern_total for _, p in profiles),
                ),
            ),
        )

    # -- builders ----------------------------------------------------------

    def _category(
        self,
        category: str,
        profiles: list[tuple[str, TextProfile]],
        total: int,
    ) -> VariationPointSpec | None:
        having = [(c, p.categories[category]) for c, p in profiles if category in p.categories]

        if not having:
            return None

        counts = [a.count for _, a in having]
        count_point = VariationPointSpec(
            name=f"{category}_count",
            source_attributes=(self._text_attribute,),
            total_observations=len(having),
            statistics=VariationStatistics(
                numeric_minimum=min(counts), numeric_maximum=max(counts)
            ),
        )
        group_points = [count_point]

        for group in GROUPS[category]:
            point = self._multi(
                group,
                [(c, a.groups.get(group, set()), a.values.get(group, {})) for c, a in having],
                len(having),
            )
            if point is not None:
                group_points.append(point)

        return VariationPointSpec(
            name=category,
            source_attributes=(self._text_attribute,),
            child_points=tuple(group_points),
            total_observations=total,
            missing_observations=total - len(having),
        )

    def _multi(
        self,
        name: str,
        observations: list[tuple[str, set[str], dict[str, Numbers]]],
        total: int,
    ) -> VariationPointSpec | None:
        occurrences: Counter[str] = Counter()
        examples: dict[str, list[str]] = defaultdict(list)
        sizes: list[int] = []
        values: dict[str, dict[str, Counter[int]]] = defaultdict(lambda: defaultdict(Counter))

        for card, variants, numbers in observations:
            if not variants:
                continue
            sizes.append(len(variants))
            for variant in variants:
                occurrences[variant] += 1
                for measure, found in numbers.get(variant, {}).items():
                    values[variant][measure][card_value(found)] += 1
                if card and len(examples[variant]) < self._max_examples:
                    examples[variant].append(card)

        if not occurrences:
            return None

        return VariationPointSpec(
            name=name,
            source_attributes=(self._text_attribute,),
            variants=tuple(
                VariantSpec(
                    name=v, occurrences=n, examples=tuple(examples[v]),
                    child_points=self._value_points(values.get(v, {}), n),
                )
                for v, n in sorted(occurrences.items(), key=lambda item: (-item[1], item[0]))
            ),
            total_observations=total,
            missing_observations=total - len(sizes),
            statistics=VariationStatistics(
                minimum_cardinality=min(sizes), maximum_cardinality=max(sizes)
            ),
        )

    def _value_points(
        self, measures: dict[str, Counter[int]], occurrences: int
    ) -> tuple[VariationPointSpec, ...]:
        """One numeric point per measure, with its values in the cards that have the ability."""
        return tuple(
            VariationPointSpec(
                name=measure,
                source_attributes=(self._text_attribute,),
                variants=tuple(VariantSpec(name=str(v), occurrences=n) for v, n in sorted(values.items())),
                total_observations=occurrences,
                missing_observations=occurrences - values.total(),
                statistics=VariationStatistics(numeric_minimum=min(values), numeric_maximum=max(values)),
            )
            for measure, values in sorted(measures.items())
        )
