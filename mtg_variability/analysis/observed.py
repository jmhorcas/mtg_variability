"""Observed configurations: cards seen through the feature model.

Two cards that the feature model cannot tell apart (every basic Plains, or
two vanilla 2/2 bears of the same colour) have the *same configuration*. The
number of **distinct configurations** is therefore the observed size of the
space, comparable with the size of the model's configuration space.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from flamapy.metamodels.fm_metamodel.models.feature_model import FeatureModel

from mtg_variability.analysis.maxima import CardinalityMaxima
from mtg_variability.feature_model.validation import (
    CardConfigurationEncoder,
    CardRecord,
)
from mtg_variability.variability.text_rules import TextRuleClassifier

ABILITY_COUNTS = (
    "Triggered Abilities Count", "Activated Abilities Count",
    "Static Abilities Count", "Replacement Effects Count",
    "Spell Abilities Count",
)


@dataclass(frozen=True)
class CardMeasure:
    """What the model says about one card."""

    name: str
    config_id: str
    size: int          # selected concrete (non-abstract) features
    text_size: int     # of which under "Text Rules"
    abilities: int     # sum of the ability counters
    keywords: int


@dataclass
class ExpansionObservation:
    """Aggregated observation of one expansion."""

    measures: list[CardMeasure] = field(default_factory=list)
    multiplicity: Counter = field(default_factory=Counter)
    example: dict[str, str] = field(default_factory=dict)
    used_features: set[str] = field(default_factory=set)
    # card name -> features it selects, abstract ones included (first printing of the name)
    features_of: dict[str, frozenset[str]] = field(default_factory=dict)
    # per variation point (index in the point list)
    point_signatures: dict[int, set[int]] = field(default_factory=dict)
    point_cards: Counter = field(default_factory=Counter)
    point_features: Counter = field(default_factory=Counter)

    @property
    def distinct_configs(self) -> int:
        return len(self.multiplicity)


class ObservedSpace:
    """Encode cards against one (usually the global) feature model."""

    def __init__(
        self,
        model: FeatureModel,
        classifier: TextRuleClassifier,
        points: list | None = None,
    ) -> None:
        # name -> indexes of the variation points whose subtree contains it
        self._point_of: dict[str, list[int]] = {}
        for index, point in enumerate(points or []):
            for name in point.subtree:
                self._point_of.setdefault(name, []).append(index)
        self.maxima = CardinalityMaxima(model)       # over every card observed
        self._encoder = CardConfigurationEncoder(model, classifier)
        self._features = {f.name: f for f in model.get_features()}
        text_root = model.get_feature_by_name("Text Rules")
        self._text = self._descendants(text_root) if text_root else set()
        keywords = model.get_feature_by_name("Keyword Abilities")
        self._keywords = {c.name for c in keywords.get_children()} if keywords else set()

    @staticmethod
    def _descendants(feature) -> set[str]:
        names: set[str] = set()
        stack = [feature]
        while stack:
            current = stack.pop()
            names.add(current.name)
            stack.extend(current.get_children())
        return names

    def measure(
        self, record: CardRecord
    ) -> tuple[CardMeasure, set[str], dict[str, bool | int]]:
        selection = self._encoder.selection(record)
        concrete = {
            n for n in selection
            if not self._features[n].is_abstract and not self._features[n].is_numerical()
        } | {n for n in selection if self._features[n].is_numerical()}

        signature = sorted(
            (name, value) for name, value in selection.items()
        )
        digest = hashlib.blake2b(repr(signature).encode("utf-8"), digest_size=8).hexdigest()

        return (
            CardMeasure(
                name=record.get("name", ""),
                config_id=digest,
                size=len(concrete),
                text_size=len(concrete & self._text),
                abilities=sum(int(selection.get(n, 0)) for n in ABILITY_COUNTS),
                keywords=len(concrete & self._keywords),
            ),
            concrete,
            selection,
        )

    def _project(self, observation: ExpansionObservation, selection: dict) -> None:
        """Group the card selection by variation point (signature = projection)."""
        by_point: dict[int, list[tuple[str, object]]] = {}
        for name, value in selection.items():
            for index in self._point_of.get(name, ()):
                by_point.setdefault(index, []).append((name, value))
        for index, items in by_point.items():
            items.sort()
            observation.point_signatures.setdefault(index, set()).add(hash(tuple(items)))
            observation.point_cards[index] += 1
            observation.point_features[index] += len(items)

    def observe(self, records: Iterable[CardRecord]) -> ExpansionObservation:
        observation = ExpansionObservation()
        for record in records:
            measure, concrete, selection = self.measure(record)
            self._project(observation, selection)
            self.maxima.add(measure.name, record.get("set", ""), selection)
            observation.measures.append(measure)
            observation.multiplicity[measure.config_id] += 1
            observation.example.setdefault(measure.config_id, measure.name)
            observation.used_features |= concrete
            observation.features_of.setdefault(measure.name, frozenset(selection))
        return observation
