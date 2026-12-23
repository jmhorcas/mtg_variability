"""Variation points of a feature model (groups of features worth analysing)."""

from __future__ import annotations

from dataclasses import dataclass

from flamapy.metamodels.fm_metamodel.models.feature_model import Feature, FeatureModel

from mtg_variability.feature_model.naming import has_only_values

MAX_DEPTH = 3


def group_kind(relation) -> str:
    """Readable name of the group type of a relation."""
    low, high, size = relation.card_min, relation.card_max, len(relation.children)
    if (low, high) == (1, 1) and size == 1:
        return "mandatory"
    if (low, high) == (0, 1) and size == 1:
        return "optional"
    if (low, high) == (1, 1):
        return "alternative"
    if (low, high) == (1, size):
        return "or"
    return f"[{low}..{high}]"


@dataclass(frozen=True)
class VariationPoint:
    """A feature with children, its path and the names of its subtree."""

    path: str
    name: str
    depth: int
    kind: str
    concrete_features: int
    subtree: frozenset[str]


def collect_points(model: FeatureModel, max_depth: int = MAX_DEPTH) -> list[VariationPoint]:
    """Features with children down to ``max_depth`` (root excluded)."""
    points: list[VariationPoint] = []

    def subtree(feature: Feature) -> set[str]:
        names = {feature.name}
        for child in feature.get_children():
            names |= subtree(child)
        return names

    def walk(feature: Feature, trail: list[str], depth: int) -> None:
        for child in feature.get_children():
            path = trail + [child.name]
            children = [c.name for c in child.get_children()]
            # An ability with its numbers is a variant, not a variation point.
            if children and not has_only_values(child.name, children) and depth + 1 <= max_depth:
                names = subtree(child)
                kinds = {group_kind(r) for r in child.get_relations()}
                points.append(
                    VariationPoint(
                        path=" > ".join(path),
                        name=child.name,
                        depth=depth + 1,
                        kind=kinds.pop() if len(kinds) == 1 else "mixed",
                        concrete_features=sum(
                            1 for n in names if not _is_abstract(model, n)
                        ),
                        subtree=frozenset(names),
                    )
                )
            walk(child, path, depth + 1)

    walk(model.root, [], 0)
    return points


def _is_abstract(model: FeatureModel, name: str) -> bool:
    feature = model.get_feature_by_name(name)
    return bool(feature and feature.is_abstract)
