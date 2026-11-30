"""Size of the configuration space of a feature model.

``ConfigurationCounter`` counts the configurations allowed by the **tree
structure** (mandatory / optional / or / alternative / cardinality groups) and
by the **domains of the Integer features** (bounds and outlier ranges read
from the model constraints). Cross-tree constraints that relate several
features (mana value vs. cost, creature => power/toughness...) are *not*
applied, so the result is an **upper bound** of the true number of
configurations. Counting with those constraints is a #SAT problem that is
intractable here (unbounded integers); the bound is exact for the structure
and therefore good to compare models of different expansions.

The count is done with Python big integers (exact) and reported as ``log10``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from flamapy.core.models.ast import ASTOperation, Node, NodeType
from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Feature,
    FeatureModel,
)


@dataclass(frozen=True)
class Domain:
    """Integer domain ``[low, high]`` minus an optional excluded interval."""

    low: int
    high: int
    excluded: tuple[int, int] | None = None

    @property
    def size(self) -> int:
        size = max(0, self.high - self.low + 1)
        if self.excluded is not None:
            lo, hi = max(self.low, self.excluded[0]), min(self.high, self.excluded[1])
            size -= max(0, hi - lo + 1)
        return max(size, 1)


def extract_domains(model: FeatureModel) -> dict[str, Domain]:
    """Read ``F => (F >= a & F <= b)`` and ``F => (F < c | F > d)``."""
    low: dict[str, int] = {}
    high: dict[str, int] = {}
    excluded: dict[str, tuple[int, int]] = {}

    for constraint in model.get_constraints():
        _scan(constraint.ast.root, low, high, excluded)

    return {
        name: Domain(low[name], high[name], excluded.get(name))
        for name in low.keys() & high.keys()
    }


def _scan(node, low: dict, high: dict, excluded: dict) -> None:
    if not isinstance(node, Node):
        return

    operation = node.data

    if _is_cmp(node, ASTOperation.GREATER_EQUALS):
        low[node.left.data] = int(node.right.data)
    elif _is_cmp(node, ASTOperation.LOWER_EQUALS):
        high[node.left.data] = int(node.right.data)
    elif (
        operation is ASTOperation.OR
        and _is_cmp(node.left, ASTOperation.LOWER)
        and _is_cmp(node.right, ASTOperation.GREATER)
        and node.left.left.data == node.right.left.data
    ):
        excluded[node.left.left.data] = (
            int(node.left.right.data),
            int(node.right.right.data),
        )
        return

    _scan(node.left, low, high, excluded)
    _scan(node.right, low, high, excluded)


def _is(node: object, node_type: NodeType) -> bool:
    return isinstance(node, Node) and node.node_type == node_type


def _is_cmp(node: object, operation: ASTOperation) -> bool:
    return (
        isinstance(node, Node)
        and node.data is operation
        and _is(node.left, NodeType.FEATURE)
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
