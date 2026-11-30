"""Counting with the flamapy Z3 plugin.

``Z3ConfigurationsNumber`` enumerates every solution (about 200 per second),
so it can only count *small* spaces. It is used (a) to count variation points
including their internal constraints and (b) as an independent check of the
structural counter (:mod:`counting`), which scales to 10^400.
"""

from __future__ import annotations

import copy

from flamapy.core.models.ast import Node, NodeType
from flamapy.metamodels.fm_metamodel.models.feature_model import Feature, FeatureModel
from flamapy.metamodels.z3_metamodel.operations import Z3ConfigurationsNumber
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3


def _names(node, found: set[str]) -> set[str]:
    if isinstance(node, Node):
        if node.node_type == NodeType.FEATURE:
            found.add(node.data)
        _names(node.left, found)
        _names(node.right, found)
    return found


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
        c for c in model.get_constraints() if _names(c.ast.root, set()) <= inside
    ]
    return FeatureModel(sub, constraints)


def z3_count(model: FeatureModel, name: str, structural: int, limit: int) -> int | None:
    """Configurations of a subtree counted by the Z3 plugin (None if too big)."""
    if structural > limit:
        return None
    sub = subtree_model(model, name)
    if sub is None:
        return None
    return Z3ConfigurationsNumber().execute(FmToZ3(sub).transform()).get_result()
