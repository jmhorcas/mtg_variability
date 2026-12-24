"""Which cards reach the maximum of each cardinality of a feature model?

The upper bound of a group ``[a..b]`` is the largest number of **different variants**
found in a single card: ``Activated Effect [1..9]`` means that the activated abilities
of some card have nine different kinds of effect between them, not that the card has nine
activated abilities (that is ``Activated Abilities Count``). This module finds those cards,
also for the counters of abilities and for the two limits on the whole card.

It counts the features that each card selects, so it is also a check of the bounds,
which Phase 2 computes in another way: ``cards_maximum`` must equal ``model_maximum``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from flamapy.core.models.ast import ASTOperation
from flamapy.metamodels.fm_metamodel.models.feature_model import FeatureModel

from mtg_variability.analysis.counting import extract_domains
from mtg_variability.feature_model.constraints.rules import KEYWORDS, PATTERN_ATTRIBUTE, TEXT_ROOT

VARIANTS, ABILITIES = "different variants", "abilities"
MAX_EXAMPLES = 5

Selection = Mapping[str, bool | int]


@dataclass
class Bound:
    """An upper bound of the model and the cards that reach the largest value."""

    path: str
    unit: str
    model_maximum: int
    selected: frozenset[str] = frozenset()    # features that count one each
    counters: frozenset[str] = frozenset()    # Integer features that count their value
    reached: int = 0
    cards: dict[str, tuple[str, tuple[str, ...]]] = field(default_factory=dict)   # name -> (set, variants)

    def add(self, card: str, code: str, selection: Selection) -> None:
        variants = self.selected & selection.keys()
        value = len(variants) + sum(int(selection[c]) for c in self.counters & selection.keys())
        if value == 0 or value < self.reached:
            return
        if value > self.reached:
            self.reached, self.cards = value, {}
        self.cards.setdefault(card, (code, tuple(sorted(variants))))      # first printing

    def row(self) -> dict[str, object]:
        examples = list(self.cards.items())
        return {
            "variation_point": self.path,
            "counts": self.unit,
            "model_maximum": self.model_maximum,
            "cards_maximum": self.reached,
            "cards_at_maximum": len(examples),
            "example_cards": "; ".join(f"{name} ({code})" for name, (code, _) in examples[:MAX_EXAMPLES]),
            "variants_of_first_example": "; ".join(examples[0][1][1]) if examples else "",
        }


class CardinalityMaxima:
    """Give it the features selected by every card; then ask for the cards at each maximum."""

    def __init__(self, model: FeatureModel) -> None:
        self._domains = extract_domains(model)
        self.bounds: list[Bound] = []
        self._walk(model.root, [])
        self._card_limits(model)

    def add(self, card: str, code: str, selection: Selection) -> None:
        for bound in self.bounds:
            bound.add(card, code, selection)

    def rows(self) -> list[dict[str, object]]:
        return [bound.row() for bound in self.bounds]

    def _walk(self, feature, trail: list[str]) -> None:
        for relation in feature.get_relations():
            if relation.card_max > 1:
                self.bounds.append(Bound(
                    " > ".join(trail), VARIANTS, relation.card_max, selected=frozenset(c.name for c in relation.children),
                ))
            for child in relation.children:
                path = [*trail, child.name]
                if self._is_counter(child):
                    self.bounds.append(Bound(
                        " > ".join(path), ABILITIES, self._domains[child.name].high, counters=frozenset({child.name}),
                    ))
                self._walk(child, path)

    def _is_counter(self, feature) -> bool:
        return feature.name.endswith(" Count") and feature.name in self._domains

    def _card_limits(self, model: FeatureModel) -> None:
        """The limits on the whole card (``rules.abilities_per_card_constraints``)."""
        features = model.get_features()
        counters = frozenset(f.name for f in features if self._is_counter(f))
        patterns = frozenset(f.name for f in features if any(a.name == PATTERN_ATTRIBUTE for a in f.get_attributes()))
        keywords = model.get_feature_by_name(KEYWORDS)
        keyword_names = frozenset(c.name for c in keywords.get_children()) if keywords else frozenset()

        for constraint in model.get_constraints():
            root = constraint.ast.root
            if root.data is not ASTOperation.LOWER_EQUALS:
                continue
            maximum = int(root.right.data)
            if root.left.data is ASTOperation.SUM and root.left.right.data == TEXT_ROOT:
                self.bounds.append(Bound(
                    f"{TEXT_ROOT} (patterns of the whole card)", VARIANTS, maximum, selected=patterns))
            else:
                self.bounds.append(Bound(
                    f"{TEXT_ROOT} (abilities of the whole card)", ABILITIES, maximum, keyword_names, counters))
