"""Domain rules that derive cross-tree constraints from a built model.

Each rule inspects the *already integrated* model and emits constraints only
when every feature it refers to exists. This keeps the template/variation
points free of hard-coded assumptions about which expansion has what, and
follows the Open/Closed principle: new rules are added without touching the
builder.

Comprehensive Rules references are given in each docstring.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from itertools import combinations
from typing import Protocol

from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Attribute,
    Constraint,
    Feature,
    FeatureModel,
    FeatureType,
)

from mtg_variability.feature_model.constraints import ast_helpers as h
from mtg_variability.feature_model.naming import COLORS


def numeric_leaves(model: FeatureModel, name: str) -> list[str]:
    """Integer features that carry the value of ``name``.

    A plain numeric feature is its own leaf; a feature split into
    ``<name> Standard`` / ``<name> Outlier`` (see outliers) has both.
    """
    feature = model.get_feature_by_name(name)
    if feature is None:
        return []
    if feature.is_numerical():
        return [feature.name]
    return [c.name for c in feature.get_children() if c.is_numerical()]


def value_expression(model: FeatureModel, name: str):
    """AST expression for the value of ``name`` (deselected leaves count 0)."""
    leaves = numeric_leaves(model, name)
    return h.addition([h.feature(n) for n in leaves]) if leaves else None


class ConstraintRule(Protocol):
    """Strategy producing zero or more constraints for a model."""

    def derive(self, model: FeatureModel) -> list[Constraint]: ...


def _has(model: FeatureModel, *names: str) -> bool:
    return all(model.get_feature_by_name(name) is not None for name in names)


def _children(model: FeatureModel, name: str) -> list[str]:
    feature = model.get_feature_by_name(name)
    return [] if feature is None else [c.name for c in feature.get_children()]


class ManaValueRule:
    """Rules 202.3 / 202.3a: mana value from the mana cost.

    Exact components (generic, colored, colorless, snow, Phyrexian) each add
    their amount. X symbols count as 0 in a card's mana value. Hybrid and
    other composite symbols can count more than one, so when any of them is
    present the equality is relaxed to ``>=`` to keep every observed card
    inside the configuration space.
    """

    EXACT = (
        "Generic Mana", "White Mana", "Blue Mana", "Black Mana", "Red Mana",
        "Green Mana", "Colorless Mana", "Snow Mana", "Phyrexian Mana",
    )
    IGNORED = ("Variable Mana",)

    def derive(self, model: FeatureModel) -> list[Constraint]:
        value = value_expression(model, "Mana Value")

        if value is None or not _has(model, "Mana Cost"):
            return []

        exact: list[str] = []
        inexact = False

        for component in _children(model, "Mana Cost"):
            leaves = numeric_leaves(model, component)
            if not leaves or component in self.IGNORED or component.startswith("Variable"):
                continue
            if component in self.EXACT:
                exact.extend(leaves)
            else:
                inexact = True

        if not exact and not inexact:
            return []

        total = h.addition([h.feature(n) for n in exact]) if exact else h.literal(0)

        # Rule 708.4 / split, adventure... cards: the mana value printed in
        # the data can include the other face, so ``>=`` holds for every
        # layout while the exact equality only holds for single-faced cards.
        constraints = [
            h.constraint(
                "mana_value_at_least_cost",
                h.implies(h.feature("Mana Cost"), h.greater_equals(value, total)),
            )
        ]
        if not inexact and _has(model, "normal"):
            constraints.append(
                h.constraint(
                    "mana_value_equals_cost_in_normal_layout",
                    h.implies(
                        h.conjunction([h.feature("Mana Cost"), h.feature("normal")]),
                        h.equals(value, total),
                    ),
                )
            )

        # A card without mana cost has mana value 0 (rule 202.3a)... unless it
        # is a face of a multi-faced card (meld, transform, split...), whose
        # printed cost lives on the other face while the mana value is
        # reported for the whole card. The rule is therefore limited to the
        # normal layout.
        if _has(model, "normal"):
            constraints.append(
                h.constraint(
                    "mana_value_without_cost_in_normal_layout",
                    h.implies(
                        h.conjunction([h.negate(h.feature("Mana Cost")), h.feature("normal")]),
                        h.equals(value, h.literal(0)),
                    ),
                )
            )

        return constraints


class PowerToughnessRule:
    """Rule 208.1: power/toughness belong to creatures (and vehicles)."""

    HOLDERS = ("Creature", "Vehicle", "Spacecraft")

    def derive(self, model: FeatureModel) -> list[Constraint]:
        if not _has(model, "Creature", "PowerToughness"):
            return []

        holders = [n for n in self.HOLDERS if _has(model, n)]
        pt = h.feature("PowerToughness")

        return [
            h.constraint(
                "creature_has_power_toughness",
                h.implies(h.feature("Creature"), pt),
            ),
            h.constraint(
                "power_toughness_only_on_holders",
                h.implies(pt, h.disjunction([h.feature(n) for n in holders])),
            ),
        ]


class LandHasNoManaCostRule:
    """Rule 202.1b: land cards normally have no mana cost."""

    def derive(self, model: FeatureModel) -> list[Constraint]:
        if not _has(model, "Land", "Mana Cost"):
            return []

        return [
            h.constraint(
                "land_has_no_mana_cost",
                h.implies(h.feature("Land"), h.negate(h.feature("Mana Cost"))),
            )
        ]


class BasicLandRule:
    """Rule 205.4c: a basic land is a land with the supertype basic."""

    def derive(self, model: FeatureModel) -> list[Constraint]:
        if not _has(model, "Basic", "Land"):
            return []

        return [
            h.constraint(
                "basic_implies_land",
                h.implies(h.feature("Basic"), h.feature("Land")),
            )
        ]


class ColorIdentityRule:
    """Rules 903.4 and 305.6: the color identity of a card.

    It has the colors of the card, of its color indicator, and of the mana symbols of
    its cost and its rules text. A basic land type also counts: a Forest has the
    ability "{T}: Add {G}". The other way round, each color of the identity needs one
    of those causes, except in cards with another face or part whose characteristics
    the model does not have (903.4d-e).
    """

    LAND_TYPES = {"White": "Plains", "Blue": "Island", "Black": "Swamp", "Red": "Mountain", "Green": "Forest"}
    OTHER_FACE_LAYOUTS = ("transform", "modal_dfc", "meld", "adventure", "prepare")
    # Vanguard avatars are not used in Commander and have no color identity.
    WITHOUT_IDENTITY = "Vanguard"
    # The model does not say the colors of these symbols, only how many there are.
    SYMBOLS_WITHOUT_COLOR = ("Hybrid Mana", "Phyrexian Mana", "Hybrid Phyrexian Mana", "Other Mana")

    def derive(self, model: FeatureModel) -> list[Constraint]:
        constraints: list[Constraint] = []

        for color in COLORS:
            identity = f"Color Identity {color}"
            if not _has(model, identity):
                continue

            causes = []
            for source in (f"Color {color}", f"Color Indicator {color}", self.LAND_TYPES[color]):
                if _has(model, source):
                    causes.append(h.feature(source))
                    constraints.append(self._enters(source, h.feature(source), h.feature(identity)))

            symbol = f"Text Symbol {color}"
            if _has(model, symbol):
                causes.append(h.feature(symbol))
                target = h.feature(identity)
                if _has(model, self.WITHOUT_IDENTITY):
                    target = h.disjunction([target, h.feature(self.WITHOUT_IDENTITY)])
                constraints.append(self._enters(symbol, h.feature(symbol), target))

            mana = f"{color} Mana"
            mana_value = value_expression(model, mana)
            if mana_value is not None:
                in_cost = h.greater(mana_value, h.literal(0))
                causes.append(in_cost)
                constraints.append(self._enters(mana, in_cost, h.feature(identity)))

            # Without these parts of the card, its identity cannot be explained.
            if causes and _has(model, "Layout", "Text Rules", "Colors", "Mana Cost"):
                causes += self._symbols_without_color(model)
                causes += [h.feature(name) for name in self.OTHER_FACE_LAYOUTS if _has(model, name)]
                constraints.append(h.constraint(
                    f"{identity}_has_a_cause".replace(" ", "_"), h.implies(h.feature(identity), h.disjunction(causes)),
                ))

        return constraints

    def _symbols_without_color(self, model: FeatureModel) -> list:
        """A hybrid symbol gives its colors to the card, and they explain the identity. If an
        ability defines the color of the card instead (a devoid card that costs {C/W}), nothing
        in the model says which color the symbol has, so it may be any."""
        amounts = [a for n in self.SYMBOLS_WITHOUT_COLOR if (a := value_expression(model, n)) is not None]
        definers = [h.feature(name) for name in ColorRule.EXCEPTIONS if _has(model, name)]
        if not amounts or not definers:
            return []
        in_cost = h.disjunction([h.greater(amount, h.literal(0)) for amount in amounts])
        return [h.conjunction([in_cost, h.disjunction(definers)])]

    @staticmethod
    def _enters(source: str, condition, identity) -> Constraint:
        return h.constraint(f"{source}_in_identity".replace(" ", "_"), h.implies(condition, identity))


class ColorRule:
    """Rule 202.2: a card has the colors of the mana symbols of its cost.

    Unless a characteristic-defining ability says otherwise: devoid (702.114), or
    "This card is colorless" (604.3).
    """

    EXCEPTIONS = ("Devoid", "Static Characteristic-defining")

    def derive(self, model: FeatureModel) -> list[Constraint]:
        exceptions = [h.feature(name) for name in self.EXCEPTIONS if _has(model, name)]
        constraints = []
        for color in COLORS:
            mana_value = value_expression(model, f"{color} Mana")
            if mana_value is None or not _has(model, f"Color {color}", "Text Rules"):
                continue
            constraints.append(h.constraint(
                f"{color}_Mana_in_color",
                h.implies(
                    h.greater(mana_value, h.literal(0)), h.disjunction([h.feature(f"Color {color}"), *exceptions]),
                ),
            ))
        return constraints


class CharacteristicOwnerRule:
    """Characteristics printed only on some card types.

    * loyalty: "a characteristic only planeswalkers have" (306.5) and every
      planeswalker card has it (209.1);
    * defense: every battle card has it (210.1) and only battles (310.4);
    * hand / life modifier: every vanguard card has them (211.1, 212.1).

    Each rule is emitted only when both features exist in the model.
    """

    # (characteristic feature, owning card type, owner => characteristic too?)
    PAIRS = (
        ("Loyalty", "Planeswalker", True),
        ("Defense", "Battle", True),
        ("Hand Modifier", "Vanguard", True),
        ("Life Modifier", "Vanguard", True),
    )

    def derive(self, model: FeatureModel) -> list[Constraint]:
        constraints: list[Constraint] = []

        for characteristic, owner, owner_has_it in self.PAIRS:
            if not _has(model, characteristic, owner):
                continue
            slug = characteristic.replace(" ", "_").lower()
            constraints.append(h.constraint(
                f"{slug}_only_on_{owner.lower()}",
                h.implies(h.feature(characteristic), h.feature(owner)),
            ))
            if owner_has_it:
                constraints.append(h.constraint(
                    f"{owner.lower()}_has_{slug}",
                    h.implies(h.feature(owner), h.feature(characteristic)),
                ))

        return constraints


class SharedSubtypesRule:
    """Rule 205.3k: spell types belong to instants and sorceries."""

    # Rule 205.3k (spell types) and 205.3m (creature types are shared by
    # creatures and kindreds, formerly "tribal").
    OWNERS = {
        "Spell subtypes": ("Instant", "Sorcery"),
        "Creature subtypes": ("Creature", "Kindred", "Tribal"),
    }

    def derive(self, model: FeatureModel) -> list[Constraint]:
        constraints: list[Constraint] = []

        for group, owners in self.OWNERS.items():
            present = [o for o in owners if _has(model, o)]
            if _has(model, group) and present:
                constraints.append(
                    h.constraint(
                        group.replace(" ", "_").lower() + "_owner",
                        h.implies(
                            h.feature(group),
                            h.disjunction([h.feature(o) for o in present]),
                        ),
                    )
                )

        return constraints


PATTERN_ATTRIBUTE = "pattern"
TEXT_ROOT, KEYWORDS = "Text Rules", "Keyword Abilities"
_NOT_ABILITIES = "Ability Words"        # no rules meaning (207.2c)


def abilities_per_card_constraints(
    model: FeatureModel, maximum_abilities: int | None, maximum_patterns: int | None
) -> list[Constraint]:
    """Limit the rules text of a card to the most that a real card has.

    The cardinality ``[a..b]`` of each group limits that group alone, so a card
    could have the maximum of keywords, triggered, activated and static abilities
    at once. Two limits on the whole card prevent it:

    * abilities: keywords plus the counts of the other categories;
    * patterns: keywords plus the conditions, costs and effects of those abilities.

    Keywords and patterns carry ``pattern 1`` so that ``sum`` can count the selected ones.
    """
    root = model.get_feature_by_name(TEXT_ROOT)
    if root is None:
        return []

    counts = []
    patterns: list[Feature] = []
    keywords = False
    for category in root.get_children():
        if category.name == KEYWORDS:
            keywords = True
            patterns.extend(category.get_children())
        elif category.name != _NOT_ABILITIES:
            for part in category.get_children():
                if numeric_leaves(model, part.name):
                    counts.append(value_expression(model, part.name))
                else:
                    patterns.extend(part.get_children())

    constraints = []
    if patterns:
        for pattern in patterns:
            pattern.add_attribute(Attribute(PATTERN_ATTRIBUTE, default_value=1))
        if maximum_patterns is not None:
            constraints.append(h.constraint(
                "patterns_per_card",
                h.lower_equals(h.attribute_sum(PATTERN_ATTRIBUTE, TEXT_ROOT), h.literal(maximum_patterns)),
            ))

    terms = counts + ([h.attribute_sum(PATTERN_ATTRIBUTE, KEYWORDS)] if keywords else [])
    if terms and maximum_abilities is not None:
        constraints.append(h.constraint(
            "abilities_per_card", h.lower_equals(h.addition(terms), h.literal(maximum_abilities)),
        ))
    return constraints


CARD_TYPES = "Card Types"


def card_type_constraints(
    model: FeatureModel, observed: Iterable[Iterable[str]] | None
) -> list[Constraint]:
    """Admit only the combinations of card types that some real card has.

    The cardinality of the group says how many types a card has, not which ones, so
    it would accept a Creature Planeswalker. Three kinds of constraint, which together
    admit exactly the observed combinations:

    * a type excludes the types that never appear with it;
    * three or more types that appear in pairs, but never all together, are excluded;
    * types that never appear on their own need another one (308.1: a kindred card
      always has another card type).
    """
    group = model.get_feature_by_name(CARD_TYPES)
    if group is None or not observed:
        return []

    types = [c.name for c in group.get_children()]      # without the excluded features
    seen = {frozenset(combination).intersection(types) for combination in observed}
    possible = {                                         # observed, or part of an observed one
        frozenset(part) for s in seen for size in range(len(s) + 1) for part in combinations(s, size)
    }
    slug = lambda names: "_".join(n.lower().replace(" ", "_") for n in names)  # noqa: E731
    selected = lambda names: h.conjunction([h.feature(n) for n in names])      # noqa: E731
    constraints = []

    for i, name in enumerate(types):
        never = [t for t in types[i + 1:] if frozenset((name, t)) not in possible]
        if never:
            constraints.append(h.constraint(
                f"{slug([name])}_never_with",
                h.implies(h.feature(name), h.negate(h.disjunction([h.feature(t) for t in never]))),
            ))

    # Larger combinations than any observed one exceed the cardinality of the group.
    for size in range(3, max(map(len, seen)) + 1):
        for names in combinations(types, size):
            if frozenset(names) not in possible and all(
                frozenset(part) in possible for part in combinations(names, size - 1)
            ):
                constraints.append(h.constraint(f"never_together_{slug(names)}", h.negate(selected(names))))

    for part in sorted(possible - seen - {frozenset()}, key=lambda p: (len(p), sorted(p))):
        names = [t for t in types if t in part]
        others = [t for t in types if t not in part and part | {t} in possible]
        constraints.append(h.constraint(
            f"{slug(names)}_needs_another_type",
            h.implies(selected(names), h.disjunction([h.feature(t) for t in others])),
        ))
    return constraints


# Characteristics whose card types the rules already state (see the rules above).
_OWNED_BY_RULES = frozenset(
    {"PowerToughness", "Power", "Toughness"} | {characteristic for characteristic, _, _ in CharacteristicOwnerRule.PAIRS}
)


def _owners(having: list[frozenset[str]]) -> list[str]:
    """Few card types such that each combination has one: first the types seen alone."""
    owners = sorted(next(iter(c)) for c in having if len(c) == 1)
    left = [c for c in having if c and c.isdisjoint(owners)]
    while left:
        owners.append(min({t for c in left for t in c}, key=lambda t: (-sum(t in c for c in left), t)))
        left = [c for c in left if owners[-1] not in c]
    return owners


def characteristic_constraints(
    model: FeatureModel,
    observed: Iterable[Iterable[str]] | None,
    characteristics: Mapping[str, Iterable[Iterable[str]]] | None,
) -> list[Constraint]:
    """A characteristic needs one of the card types that have it on some real card.

    ``characteristics`` goes from the feature name to the combinations of card types with
    some card that has it. Nothing is added when every combination admits it.
    """
    group = model.get_feature_by_name(CARD_TYPES)
    if group is None or not observed or not characteristics:
        return []

    types = [c.name for c in group.get_children()]      # without the excluded features
    every = {frozenset(combination) for combination in observed}
    constraints = []
    for name, combinations_with_it in characteristics.items():
        having = {frozenset(c) for c in combinations_with_it}
        if name in _OWNED_BY_RULES or not _has(model, name):
            continue
        if not all(c <= set(types) for c in having):
            continue                                     # on cards of an excluded type
        owners = _owners(sorted(having, key=sorted))
        if all(not c.isdisjoint(owners) for c in every):
            continue
        allowed = [h.feature(t) for t in types if t in owners]
        if frozenset() in having:                        # also on some card without card types
            allowed.append(h.negate(h.disjunction([h.feature(t) for t in types if t not in owners])))
        constraints.append(h.constraint(
            f"{name.lower().replace(' ', '_')}_card_types", h.implies(h.feature(name), h.disjunction(allowed)),
        ))
    return constraints


def default_rules() -> tuple[ConstraintRule, ...]:
    """Rules applied by default, in a deterministic order."""
    return (
        ManaValueRule(),
        PowerToughnessRule(),
        LandHasNoManaCostRule(),
        BasicLandRule(),
        ColorIdentityRule(),
        ColorRule(),
        SharedSubtypesRule(),
        CharacteristicOwnerRule(),
    )
