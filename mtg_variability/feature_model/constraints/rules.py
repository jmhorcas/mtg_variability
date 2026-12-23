"""Domain rules that derive cross-tree constraints from a built model.

Each rule inspects the *already integrated* model and emits constraints only
when every feature it refers to exists. This keeps the template/variation
points free of hard-coded assumptions about which expansion has what, and
follows the Open/Closed principle: new rules are added without touching the
builder.

Comprehensive Rules references are given in each docstring.
"""

from __future__ import annotations

from typing import Protocol

from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Constraint,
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
    """Rules 903.4 / 204: colors enter the color identity.

    A color of the card, of its color indicator or of a colored mana symbol
    in its cost is always part of the color identity. The reverse is not
    imposed (identity also depends on rules text).
    """

    def derive(self, model: FeatureModel) -> list[Constraint]:
        constraints: list[Constraint] = []

        for color in COLORS:
            identity = f"Color Identity {color}"

            if not _has(model, identity):
                continue

            for prefix in ("Color", "Color Indicator"):
                source = f"{prefix} {color}"
                if _has(model, source):
                    constraints.append(
                        h.constraint(
                            f"{source}_in_identity".replace(" ", "_"),
                            h.implies(h.feature(source), h.feature(identity)),
                        )
                    )

            mana = f"{color} Mana"
            mana_value = value_expression(model, mana)
            if mana_value is not None:
                constraints.append(
                    h.constraint(
                        f"{mana}_in_identity".replace(" ", "_"),
                        h.implies(
                            h.greater(mana_value, h.literal(0)),
                            h.feature(identity),
                        ),
                    )
                )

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


def default_rules() -> tuple[ConstraintRule, ...]:
    """Rules applied by default, in a deterministic order."""
    return (
        ManaValueRule(),
        PowerToughnessRule(),
        LandHasNoManaCostRule(),
        BasicLandRule(),
        ColorIdentityRule(),
        SharedSubtypesRule(),
        CharacteristicOwnerRule(),
    )
