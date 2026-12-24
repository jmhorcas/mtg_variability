"""Counting with the flamapy Z3 plugin.

``Z3ConfigurationsNumber`` enumerates every solution (about 200 per second),
so it can only count *small* spaces. It is used on the variation points, as an
independent check of our exact counter (:mod:`exact_counting`).
"""

from __future__ import annotations

import copy

from flamapy.metamodels.fm_metamodel.models.feature_model import Feature, FeatureModel
from flamapy.metamodels.z3_metamodel.operations import Z3ConfigurationsNumber

from mtg_variability.feature_model.constraints.ast_helpers import feature_names
from mtg_variability.feature_model.z3_translation import to_z3


def subtree_names(feature: Feature) -> set[str]:
    names = {feature.name}
    for child in feature.get_children():
        names |= subtree_names(child)
    return names


def subtree_model(model: FeatureModel, name: str) -> FeatureModel | None:
    """Model made of one subtree and the constraints that only mention it."""
    feature = model.get_feature_by_name(name)
    if feature is None:
        return None
    sub = copy.deepcopy(feature)
    sub.parent = None
    inside = subtree_names(sub)
    constraints = [
        c for c in model.get_constraints() if feature_names(c.ast.root) <= inside
    ]
    return FeatureModel(sub, constraints)


def z3_count(model: FeatureModel, name: str, expected: int, limit: int) -> int | None:
    """Configurations of a subtree counted by the Z3 plugin (None if too big)."""
    if expected > limit:
        return None
    sub = subtree_model(model, name)
    if sub is None:
        return None
    return Z3ConfigurationsNumber().execute(to_z3(sub)).get_result()
