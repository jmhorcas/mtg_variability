"""Derived cross-tree constraints for MTG feature models."""

from mtg_variability.feature_model.constraints.rules import (
    CharacteristicOwnerRule,
    BasicLandRule,
    ColorIdentityRule,
    ConstraintRule,
    LandHasNoManaCostRule,
    ManaValueRule,
    PowerToughnessRule,
    SharedSubtypesRule,
    default_rules,
)

__all__ = [
    "CharacteristicOwnerRule",
    "BasicLandRule",
    "ColorIdentityRule",
    "ConstraintRule",
    "LandHasNoManaCostRule",
    "ManaValueRule",
    "PowerToughnessRule",
    "SharedSubtypesRule",
    "default_rules",
]
