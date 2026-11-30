"""Attach Comprehensive Rules wording to features.

Every feature carrying a ``rule`` attribute gets a ``doc`` attribute holding
the official excerpt of that rule. Features without ``rule`` get one inferred
by a chain of resolvers (card types, supertypes, keywords, colors), which
keeps the builders free from rule-number knowledge (Chain of Responsibility).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Attribute,
    Feature,
    FeatureModel,
)

from mtg_variability.feature_model import uvl_text
from mtg_variability.rules import ComprehensiveRules

RuleResolver = Callable[[Feature, ComprehensiveRules], "str | None"]

_PLURALS = {"Sorcery": "Sorceries", "Kindred": "Kindreds", "Tribal": "Kindreds"}
_COLOR_PREFIXES = ("Color ", "Color Identity ", "Color Indicator ")
_KEYWORD_GROUPS = {"Keyword Abilities", "Keyword Actions"}


def _attribute(feature: Feature, name: str) -> Attribute | None:
    return next((a for a in feature.get_attributes() if a.name == name), None)


def _parent_name(feature: Feature) -> str | None:
    return feature.parent.name if feature.parent is not None else None


def card_type_rule(feature: Feature, rules: ComprehensiveRules) -> str | None:
    """Card types: rules 301-310 (``Creature`` -> ``Creatures``)."""
    if _parent_name(feature) != "Card Types":
        return None
    name = feature.name.split(" (")[0]
    return rules.heading_number(_PLURALS.get(name, f"{name}s"))


def supertype_rule(feature: Feature, rules: ComprehensiveRules) -> str | None:
    return "205.4" if _parent_name(feature) == "Supertypes" else None


def subtype_rule(feature: Feature, rules: ComprehensiveRules) -> str | None:
    parent = _parent_name(feature)
    return "205.3" if parent and parent.endswith(" subtypes") else None


def color_rule(feature: Feature, rules: ComprehensiveRules) -> str | None:
    if feature.name.startswith(_COLOR_PREFIXES) and feature.name.split()[-1] in {
        "White", "Blue", "Black", "Red", "Green",
    }:
        return "105.1"
    return None


def keyword_rule(feature: Feature, rules: ComprehensiveRules) -> str | None:
    """Keyword abilities (702) and actions (701) found by heading."""
    if _parent_name(feature) not in _KEYWORD_GROUPS:
        return None
    return rules.keyword_number(feature.name)


# Leaves that share their group's rule (supertypes, subtypes, colors) are
# not documented one by one: the group already carries the excerpt.
def effect_rule(feature: Feature, rules: ComprehensiveRules) -> str | None:
    """Effects named after keyword actions (``Triggered Destroy`` -> 701.8)."""
    parent = _parent_name(feature)
    if not parent or not parent.endswith(" Effect"):
        return None
    prefix, _, action = feature.name.partition(" ")
    return rules.keyword_number(action) if prefix in {"Triggered", "Activated", "Spell"} else None


DEFAULT_RESOLVERS: tuple[RuleResolver, ...] = (card_type_rule, keyword_rule, effect_rule)


def sanitize(text: str) -> str:
    """Make text safe inside a UVL single-quoted string (ASCII only)."""
    return uvl_text.attribute_string(text)


def strip_attributes(model: FeatureModel, names: Sequence[str]) -> None:
    """Remove the given attributes (e.g. ``doc``, ``rule``) from every feature."""
    unwanted = set(names)
    for feature in model.get_features():
        feature.attributes = [
            a for a in feature.get_attributes() if a.name not in unwanted
        ]


class RuleDocumenter:
    """Fill ``rule`` (when inferable) and ``doc`` (from the rules text)."""

    def __init__(
        self,
        rules: ComprehensiveRules,
        resolvers: Sequence[RuleResolver] = DEFAULT_RESOLVERS,
        max_chars: int = 400,
    ) -> None:
        self._rules = rules
        self._resolvers = tuple(resolvers)
        self._max_chars = max_chars

    def apply(self, model: FeatureModel) -> None:
        for feature in model.get_features():
            number = self._rule_number(feature)

            if number is None:
                continue

            excerpt = self._rules.excerpt(number, self._max_chars)

            if excerpt is not None:
                self._set(feature, "doc", sanitize(excerpt))

    def _rule_number(self, feature: Feature) -> str | None:
        existing = _attribute(feature, "rule")

        if existing is not None:
            return str(existing.default_value)

        for resolver in self._resolvers:
            number = resolver(feature, self._rules)
            if number is not None:
                self._set(feature, "rule", number)
                return number

        return None

    @staticmethod
    def _set(feature: Feature, name: str, value: str) -> None:
        current = _attribute(feature, name)
        if current is not None:
            current.default_value = value
        else:
            feature.add_attribute(Attribute(name, default_value=value))
