"""Upper bound of the configuration space of a feature model.

``ConfigurationCounter`` counts the configurations allowed by the **tree
structure** (mandatory / optional / or / alternative / cardinality groups) and
by the **domains of the Integer features** (bounds and outlier values read
from the model constraints). Cross-tree constraints that relate several
features (mana value vs. cost, creature => power/toughness, abilities per
card...) are *not* applied, so the result is an **upper bound**.
:mod:`exact_counting` gives the exact number; the difference between both is
what the constraints remove.

The count is done with Python big integers and reported as ``log10``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from flamapy.core.models.ast import ASTOperation, Node, NodeType
from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Constraint,
    Feature,
    FeatureModel,
)


@dataclass(frozen=True)
class Domain:
    """Values of an Integer feature: ``[low, high]`` or an explicit set."""

    low: int
    high: int
    values: frozenset[int] | None = None

    @property
    def size(self) -> int:
        if self.values is not None:
            return len(self.values)
        return max(1, self.high - self.low + 1)


def extract_domains(model: FeatureModel) -> dict[str, Domain]:
    """Domains of the Integer features, read from the constraints of the model."""
    found = (domain_of_constraint(constraint) for constraint in model.get_constraints())
    return dict(domain for domain in found if domain is not None)


def domain_of_constraint(constraint: Constraint) -> tuple[str, Domain] | None:
    """Read ``F => (F >= a & F <= b)`` or ``F => (F == v1 | F == v2 ...)``.

    None if the constraint is anything else.
    """
    root = constraint.ast.root
    if not (_is_operation(root, ASTOperation.IMPLIES) and _is(root.left, NodeType.FEATURE)):
        return None
    name, body = root.left.data, root.right
    if (
        _is_operation(body, ASTOperation.AND)
        and _is_cmp(body.left, ASTOperation.GREATER_EQUALS, name)
        and _is_cmp(body.right, ASTOperation.LOWER_EQUALS, name)
    ):
        return name, Domain(int(body.left.right.data), int(body.right.right.data))
    values = _listed_values(body, name)
    return (name, Domain(min(values), max(values), frozenset(values))) if values else None


def _listed_values(node: object, name: str) -> set[int] | None:
    """Values of ``F == v1 | F == v2 ...`` (None if the node is anything else)."""
    if _is_cmp(node, ASTOperation.EQUALS, name):
        return {int(node.right.data)}
    if _is_operation(node, ASTOperation.OR):
        left, right = _listed_values(node.left, name), _listed_values(node.right, name)
        return left | right if left and right else None
    return None


def _is_operation(node: object, operation: ASTOperation) -> bool:
    return isinstance(node, Node) and node.data is operation


def _is(node: object, node_type: NodeType) -> bool:
    return isinstance(node, Node) and node.node_type == node_type


def _is_cmp(node: object, operation: ASTOperation, name: str) -> bool:
    """``name <operation> literal``."""
    return (
        _is_operation(node, operation)
        and _is(node.left, NodeType.FEATURE)
        and node.left.data == name
        and _is(node.right, NodeType.LITERAL)
    )


class ConfigurationCounter:
    """Exact structural count of configurations (see module docstring)."""

    def __init__(self, model: FeatureModel) -> None:
        self._model = model
        self._domains = extract_domains(model)
        self._memo: dict[str, int] = {}

    def count(self) -> int:
        return self.feature_count(self._model.root)

    def log10(self) -> float:
        return _log10(self.count())

    def feature_count(self, feature: Feature) -> int:
        """Configurations of the subtree of ``feature`` *given* it is selected."""
        cached = self._memo.get(feature.name)
        if cached is not None:
            return cached

        total = 1
        if feature.is_numerical():
            domain = self._domains.get(feature.name)
            total = domain.size if domain else 1

        for relation in feature.get_relations():
            total *= self._relation_count(relation)

        self._memo[feature.name] = total
        return total

    def count_by_name(self, name: str) -> int:
        """Configurations of the subtree named ``name`` (0 if it does not exist)."""
        feature = self._model.get_feature_by_name(name)
        return self.feature_count(feature) if feature is not None else 0

    def contributions(self) -> dict[str, float]:
        """``log10`` of the subtree count of each child of the root."""
        return {
            child.name: _log10(self.feature_count(child))
            for child in self._model.root.get_children()
        }

    def _relation_count(self, relation) -> int:
        counts = [self.feature_count(child) for child in relation.children]
        upper = min(relation.card_max, len(counts))
        # e[k] = elementary symmetric polynomial of degree k of the counts:
        # the number of ways to pick k children, weighted by their subtrees.
        e = [1] + [0] * upper
        for value in counts:
            for k in range(upper, 0, -1):
                e[k] += e[k - 1] * value
        return sum(e[relation.card_min : upper + 1])


def _log10(value: int) -> float:
    return math.log10(value) if value > 0 else float("-inf")
