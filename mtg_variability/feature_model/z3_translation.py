"""Translation of feature models to Z3, with an efficient encoding of ``[a..b]`` groups.

The flamapy Z3 plugin (2.9, 3.0.0.dev0) writes one clause per *forbidden combination*
of children, a number exponential in the size of the group: our groups have up to
hundreds of children and the translation never finishes. ``AtLeast`` and ``AtMost`` are
the native constraints of Z3 for the same meaning. The rest is the plugin's encoding.
This module is not needed with a plugin that already does it.
"""

from __future__ import annotations

import z3
from flamapy.metamodels.fm_metamodel.models.feature_model import FeatureModel, Relation
from flamapy.metamodels.z3_metamodel.models import Z3Model
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3


class _GroupAwareFmToZ3(FmToZ3):
    def _add_cardinality_formula(self, relation: Relation) -> None:
        model = self.destination_model
        parent = model.get_variable(relation.parent.name).sel
        children = [model.get_variable(child.name).sel for child in relation.children]
        highest = len(children) if relation.card_max == -1 else relation.card_max

        for child in children:
            model.add_constraint(z3.Implies(child, parent))
        if relation.card_min > 0:
            model.add_constraint(z3.Implies(parent, z3.AtLeast(*children, relation.card_min)))
        if highest < len(children):
            model.add_constraint(z3.AtMost(*children, highest))


def to_z3(model: FeatureModel) -> Z3Model:
    """Z3 model of a feature model."""
    return _GroupAwareFmToZ3(model).transform()
