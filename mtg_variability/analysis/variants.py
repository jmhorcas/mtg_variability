"""How often is each variant used, in the published cards and in the models?

A variation point here is a group of alternatives (keywords, card types, triggers...) and its
variants are the features to choose from. For each variant this module puts side by side:

* the published cards that have it;
* the configurations of a feature model that have it, counted exactly.

Both are given as a share of the cards (configurations) **that use the variation point**. The
variants of a group are not exclusive, so the shares of a point can add up to more than 100%.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from flamapy.metamodels.fm_metamodel.models.feature_model import FeatureModel

from mtg_variability.analysis.exact_counting import ExactCounter
from mtg_variability.analysis.formatting import sci


def variant_points(model: FeatureModel) -> dict[str, str]:
    """Name -> path of the features with a group of variants, in model order.

    Groups made only of numbers are left out: they are one value split in two ranges.
    """
    points: dict[str, str] = {}

    def walk(feature, trail: list[str]) -> None:
        if any(len(r.children) > 1 and not all(c.is_numerical() for c in r.children) for r in feature.get_relations()):
            points[feature.name] = " > ".join(trail)
        for child in feature.get_children():
            walk(child, [*trail, child.name])

    walk(model.root, [])
    return points


def variant_rows(
    points: Mapping[str, str], model: FeatureModel, counter: ExactCounter, cards_of: Mapping[str, int], total_cards: int,
) -> list[dict[str, Any]]:
    """One row per variant of ``model``, the most used first within each point.

    ``points`` come from the global model, whose names every model shares; ``cards_of``
    says how many of the ``total_cards`` cards select each feature.
    """
    here = [f for f in map(model.get_feature_by_name, points) if f is not None and f.get_children()]
    configurations = counter.counts_with([n for f in here for n in (f.name, *(c.name for c in f.get_children()))])
    space = counter.count()
    rows = []
    for point in here:
        using = cards_of.get(point.name, 0)
        ordered = sorted((c.name for c in point.get_children()), key=lambda n: (-cards_of.get(n, 0), n))
        for rank, name in enumerate(ordered, start=1):
            cards, amount = cards_of.get(name, 0), configurations[name]
            shares = _percent(cards, using), _percent(amount, configurations[point.name])
            rows.append({
                "variation_point": points[point.name], "variant": name, "rank": rank,
                "cards": cards, "cards_pct": _percent(cards, total_cards), "cards_pct_of_point": shares[0],
                "model_configurations": amount, "model_configurations_sci": sci(amount),
                "model_pct": _percent(amount, space), "model_pct_of_point": shares[1],
                "cards_to_model_ratio": _significant(shares[0] / shares[1]) if shares[1] else "",
            })
    return rows


def _percent(part: int, whole: int) -> float:
    """Above 50, the digits kept are those of what is missing: 99.99996 is not 100."""
    if not whole:
        return 0.0
    if 2 * part <= whole:
        return _significant(100 * part / whole)
    share = round(100 - _significant(100 * (whole - part) / whole), 10)
    return min(share, 100 - 1e-10) if part < whole else share


def _significant(value: float) -> float:
    return float(f"{value:.5g}")
