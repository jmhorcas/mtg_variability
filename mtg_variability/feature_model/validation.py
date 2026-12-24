"""Check that generated feature models cover the observed cards.

The goal of Phase 3 is an *abstraction*: every observed configuration must
belong to the configuration space (soundness w.r.t. the data), while extra
configurations are tolerated. This module measures the first property by
encoding each card as a full configuration and asking Z3 whether the model
accepts it.
"""

from __future__ import annotations

import ast
import csv
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from flamapy.metamodels.configuration_metamodel.models.configuration import (
    Configuration,
)
from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Feature,
    FeatureModel,
)
from flamapy.metamodels.z3_metamodel.operations import (
    Z3SatisfiableConfiguration,
)

from mtg_variability.feature_model import naming, uvl_text
from mtg_variability.feature_model.z3_translation import to_z3
from mtg_variability.utils.faces import full_type_line
from mtg_variability.variability.extractors.mana_cost import ManaCostExtractor
from mtg_variability.variability.legacy_types import canonical_card_type
from mtg_variability.variability.numbers import split_number
from mtg_variability.variability.text_rules import TextRuleClassifier
from mtg_variability.variability.text_rules.quantities import Numbers, card_value

CardRecord = Mapping[str, str]

_SUPERTYPES = {"Basic", "Legendary", "Ongoing", "Snow", "World"}
# Card types that use the subtypes of another one (205.3) -> name of the shared group.
_SUBTYPES_SHARED_WITH = {
    "Kindred": "Creature", "Instant": "Spell", "Sorcery": "Spell", "Plane": "Planar", "Phenomenon": "Planar",
}
_MANA_SYMBOL = re.compile(r"\{([^}]*)\}")
_EXACT_SYMBOLS = {
    "W": "White Mana", "U": "Blue Mana", "B": "Black Mana",
    "R": "Red Mana", "G": "Green Mana", "C": "Colorless Mana",
    "S": "Snow Mana",
}


def _as_list(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return []
    try:
        value = ast.literal_eval(raw)
    except (ValueError, SyntaxError):
        return [raw.strip()]
    return [str(v) for v in value] if isinstance(value, (list, tuple)) else [str(value)]


class CardConfigurationEncoder:
    """Translate a card record into a full configuration of a model."""

    def __init__(
        self,
        model: FeatureModel,
        classifier: TextRuleClassifier | None = None,
    ) -> None:
        self._model = model
        self._classifier = classifier
        self._cost_parser = ManaCostExtractor(attribute="mana_cost")
        self._features = {f.name: f for f in model.get_features()}

    def selection(self, record: CardRecord) -> dict[str, bool | int]:
        """Selected features of a card: ``{name: True | integer value}``."""
        selected: set[str] = set()
        values: dict[str, int | float] = {}

        self._type_line(record, selected)
        self._colors(record, selected)
        self._mana(record, selected, values)
        self._power_toughness(record, selected, values)
        self._text_rules(record, selected, values)
        for column, base in (("loyalty", "Loyalty"), ("defense", "Defense"),
                             ("hand", "Hand Modifier"), ("life", "Life Modifier")):
            self._characteristic(record, column, base, selected, values)

        layout = (record.get("layout") or "").strip()
        if layout in self._features:
            selected.add(layout)

        self._close(selected)

        return {
            name: (values.get(name, 0) if self._features[name].is_numerical() else True)
            for name in selected
        }

    def encode(self, record: CardRecord) -> dict[str, bool | int | float]:
        """Closed-world configuration: every Boolean feature is explicit.

        The Z3 plugin treats absent features as *unconstrained* (the solver may
        select them), so every feature is given explicitly: ``True``/the value when
        the card selects it, ``False`` otherwise (numeric ones included).
        """
        chosen = self.selection(record)
        configuration: dict[str, bool | int | float] = {}
        for name, feature in self._features.items():
            if name in chosen:
                configuration[name] = chosen[name]
            else:
                # An unselected numeric feature must be given False too: if it is
                # omitted the solver is free to *select* it, which would accept
                # cards that lack a required characteristic (e.g. a battle
                # without defense). Giving 0 instead would be wrong (selected, value 0).
                configuration[name] = False
        return configuration

    # -- helpers -----------------------------------------------------------

    def _pick(self, name: str, owner: str | None = None) -> str | None:
        name = uvl_text.feature_name(name)
        if name in self._features:
            return name
        if owner and f"{name} ({owner})" in self._features:
            return f"{name} ({owner})"
        return None

    def _subtype(self, phrase: str, card_types: list[str]) -> str | None:
        """Feature of a subtype, below one of the card types of the card.

        The same word can be a subtype of two card types (``Spacecraft`` of artifacts and
        ``Spacecraft (Planar)``), or be unknown as a subtype of this one.
        """
        name = uvl_text.feature_name(phrase)
        for card_type in card_types:
            owner = _SUBTYPES_SHARED_WITH.get(card_type, card_type)
            for candidate in (name, f"{name} ({owner})"):
                if self._hangs_from(candidate, f"{owner} subtypes"):
                    return candidate
        return None

    def _hangs_from(self, name: str, group: str) -> bool:
        feature = self._features.get(name)
        return feature is not None and feature.parent is not None and feature.parent.name == group

    def _type_line(self, record: CardRecord, selected: set[str]) -> None:
        line = record.get("type") or ""
        left, _, _ = line.partition("—")
        words = [canonical_card_type(w).capitalize() for w in left.split()]
        card_types = [w for w in words if w not in _SUPERTYPES]

        for word in words:
            group = "Supertypes" if word in _SUPERTYPES else "Card Types"
            if self._hangs_from(word, group):
                selected.add(word)

        # Subtypes come from the type line itself (the ``subtypes`` column is only
        # informational): greedy match of multi-word subtypes ("Time Lord").
        tokens = line.partition("\u2014")[2].split()
        index = 0
        while index < len(tokens):
            for size in (3, 2, 1):
                phrase = " ".join(tokens[index:index + size])
                found = self._subtype(phrase, card_types)
                if found:
                    selected.add(found)
                    index += size
                    break
            else:
                index += 1

    def _colors(self, record: CardRecord, selected: set[str]) -> None:
        for column, point in (("colors", "colors"), ("color_identity", "color_identity"),
                              ("color_indicator", "color_indicator")):
            for symbol in _as_list(record.get(column)):
                name = naming.color_variant_name(point, symbol)
                if name in self._features:
                    selected.add(name)

    def _mana(
        self,
        record: CardRecord,
        selected: set[str],
        values: dict[str, int | float],
    ) -> None:
        cmc = (record.get("cmc") or "").strip()
        if cmc and "Mana Value" in self._features:
            split = split_number(cmc)
            if split is not None:
                self._assign("Mana Value", split.integer, split.half, selected, values)

        cost = (record.get("mana_cost") or "").strip()
        if not cost or "Mana Cost" not in self._features:
            return

        selected.add("Mana Cost")
        # Same parser as Phase 2: symbols are classified identically in the
        # extraction and in the validation (no second, divergent heuristic).
        parts: dict[str, int] = {}
        for key, amount in self._cost_parser.parse_cost(cost).items():
            if ":" in key:           # per-symbol breakdowns are not modeled
                continue
            name = naming.mana_component_name(key)
            parts[name] = parts.get(name, 0) + amount

        # Every component of the cost exists once the cost exists (0 if absent).
        for component in self._features["Mana Cost"].get_children():
            self._assign(
                component.name, parts.get(component.name, 0), False, selected, values
            )

    def _power_toughness(
        self,
        record: CardRecord,
        selected: set[str],
        values: dict[str, int | float],
    ) -> None:
        for label, column in (("Power", "power"), ("Toughness", "toughness")):
            raw = (record.get(column) or "").strip()
            if not raw:
                continue
            try:
                split = split_number(raw)
            except ValueError:
                split = None
            if split is not None:
                self._assign(f"{label} value", split.integer, split.half, selected, values)
                continue
            special = naming.special_value_name(label, raw)
            if special in self._features:
                selected.add(special)

    def _characteristic(
        self,
        record: CardRecord,
        column: str,
        base: str,
        selected: set[str],
        values: dict[str, int | float],
    ) -> None:
        """Loyalty, defense, hand/life modifier: number, half or symbolic value."""
        raw = (record.get(column) or "").strip()
        if not raw or base not in self._features:
            return
        try:
            split = split_number(raw)
        except ValueError:
            split = None
        # With symbolic values in the data the Integer is "<base> value".
        numeric_base = f"{base} value" if f"{base} value" in self._features else base
        if split is not None:
            self._assign(numeric_base, split.integer, split.half, selected, values)
        else:
            special = naming.special_value_name(base, raw)
            if special in self._features:
                selected.add(special)

    def _text_rules(
        self,
        record: CardRecord,
        selected: set[str],
        values: dict[str, int | float],
    ) -> None:
        if self._classifier is None:
            return
        text = (record.get("text") or "").strip()
        if not text:
            return

        profile = self._classifier.classify(
            text, record.get("name", ""), full_type_line(record)
        )

        def pick(name: str) -> str | None:
            name = uvl_text.feature_name(name)
            if name in self._features:
                return name
            alternative = naming.text_collision_name(name)
            return alternative if alternative in self._features else None

        def select(name: str, numbers: Numbers) -> None:
            feature = pick(name)
            if feature is None:
                return
            selected.add(feature)
            for measure, found in numbers.items():
                self._assign(
                    naming.ability_value_name(feature, measure), card_value(found), False, selected, values
                )

        for variant in profile.keywords:
            select(variant, profile.keyword_values.get(variant, {}))
        for variant in profile.ability_words:
            select(variant, {})

        for color in profile.mana_colors:
            select(naming.text_variant_name("mana_symbols", color), {})

        for category, ability in profile.categories.items():
            category_feature = naming.text_point_name(category)
            if category_feature in self._features:      # may be excluded from the model
                selected.add(category_feature)
            count = naming.text_point_name(f"{category}_count")
            self._assign(count, ability.count, False, selected, values)
            for group, variants in ability.groups.items():
                for variant in variants:
                    select(
                        naming.text_variant_name(group, variant),
                        ability.values.get(group, {}).get(variant, {}),
                    )

    def _assign(
        self,
        base: str,
        value: int,
        half: bool,
        selected: set[str],
        values: dict[str, int | float],
    ) -> None:
        """Select the leaf that carries ``value`` for numeric feature ``base``.

        Plain numeric features are their own leaf. Features split into
        ``Standard``/``Outlier`` use the outlier leaf when the value falls
        outside the regular range (``core_range`` attribute).
        """
        feature = self._features.get(base)
        if feature is None:
            return

        target = base
        if not feature.is_numerical():
            target = f"{base} Standard"
            outlier = f"{base} Outlier"
            if outlier in self._features and not self._in_core(outlier, value):
                target = outlier
            if target not in self._features:
                return

        selected.add(target)
        values[target] = value
        if half and f"{target} Half" in self._features:
            selected.add(f"{target} Half")

    def _in_core(self, outlier: str, value: int) -> bool:
        for attribute in self._features[outlier].get_attributes():
            if attribute.name == "core_range":
                low, high = str(attribute.default_value).split("..")
                return int(low) <= value <= int(high)
        return False

    def _close(self, selected: set[str]) -> None:
        """Add ancestors and mandatory single-child descendants."""
        for name in list(selected):
            feature: Feature | None = self._features[name]
            while feature is not None:
                selected.add(feature.name)
                feature = feature.parent

        changed = True
        while changed:
            changed = False
            for name in list(selected):
                for relation in self._features[name].get_relations():
                    if relation.card_min == 1 and len(relation.children) == 1:
                        child = relation.children[0].name
                        if child not in selected:
                            selected.add(child)
                            changed = True
                    elif relation.card_min >= 1 and relation.children:
                        # Group feature without chosen child (e.g. empty
                        # subtypes) is represented by the group being absent.
                        pass


@dataclass
class CoverageReport:
    """Outcome of checking observed cards against a model."""

    total: int = 0
    accepted: int = 0
    rejected_examples: list[str] = field(default_factory=list)

    @property
    def ratio(self) -> float:
        return self.accepted / self.total if self.total else 1.0


def check_coverage(
    model: FeatureModel,
    records: Iterable[CardRecord],
    *,
    max_examples: int = 10,
    classifier: TextRuleClassifier | None = None,
) -> CoverageReport:
    """Count how many cards are valid configurations of ``model``."""
    z3_model = to_z3(model)
    encoder = CardConfigurationEncoder(model, classifier)
    report = CoverageReport()

    for record in records:
        report.total += 1
        configuration = Configuration(encoder.encode(record))
        operation = Z3SatisfiableConfiguration()
        operation.set_configuration(configuration)

        if operation.execute(z3_model).get_result():
            report.accepted += 1
        elif len(report.rejected_examples) < max_examples:
            report.rejected_examples.append(record.get("name", "<unnamed>"))

    return report


def read_cards(path: Path) -> Iterator[CardRecord]:
    """Read one expansion CSV."""
    with path.open(encoding="utf-8", newline="") as handle:
        yield from csv.DictReader(handle)
