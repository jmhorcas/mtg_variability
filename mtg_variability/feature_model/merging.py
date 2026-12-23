"""Merge per-expansion variability specifications into a global one.

Merge semantics (union of observed variability):

* variants and child points are united by name;
* numeric bounds and cardinalities widen (min of minima, max of maxima);
* half values are admitted if any expansion has them;
* ``occurrences`` keep the maximum, because the same Oracle card is printed
  in several expansions and summing would inflate counts;
* observation counters are summed;
* the value of an ability becomes optional if some expansion has the ability
  only without a fixed number (``Scry X``).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any


def merge_specifications(
    specifications: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Merge expansion specifications into a global specification."""
    if not specifications:
        raise ValueError("At least one specification is required.")

    merged = deepcopy(dict(specifications[0]))
    merged["expansion_code"] = "ALL_EXPANSIONS"
    merged["expansion_name"] = "All expansions"

    total_cards = merged.get("total_cards", 0)
    if not isinstance(total_cards, int):
        raise ValueError("total_cards must be an integer.")

    points = {
        point["name"]: point
        for point in merged.get("variation_points", [])
    }

    for specification in specifications[1:]:
        cards = specification.get("total_cards", 0)

        if not isinstance(cards, int):
            raise ValueError("total_cards must be an integer.")

        total_cards += cards

        for source_point in specification.get("variation_points", []):
            name = source_point["name"]

            if name not in points:
                copied = deepcopy(source_point)
                merged.setdefault("variation_points", []).append(copied)
                points[name] = copied
            else:
                _merge_variation_point(points[name], source_point)

    merged["total_cards"] = total_cards
    return merged


def _merge_variation_point(
    target: dict[str, Any],
    source: Mapping[str, Any],
) -> None:
    """Merge one variation point recursively."""
    target["total_observations"] = (
        target.get("total_observations", 0)
        + source.get("total_observations", 0)
    )
    target["missing_observations"] = (
        target.get("missing_observations", 0)
        + source.get("missing_observations", 0)
    )

    target["source_attributes"] = list(
        dict.fromkeys(
            [
                *target.get("source_attributes", []),
                *source.get("source_attributes", []),
            ]
        )
    )

    target_variants = {
        variant["name"]: variant
        for variant in target.get("variants", [])
    }

    for source_variant in source.get("variants", []):
        name = source_variant["name"]

        if name not in target_variants:
            copied = deepcopy(source_variant)
            target.setdefault("variants", []).append(copied)
            target_variants[name] = copied
            continue

        target_variant = target_variants[name]

        # Keep the highest occurrence count to avoid inflating counts
        # when the same Oracle card appears in multiple expansions.
        target_variant["occurrences"] = max(
            target_variant.get("occurrences", 0),
            source_variant.get("occurrences", 0),
        )

        target_variant["examples"] = list(
            dict.fromkeys(
                [
                    *target_variant.get("examples", []),
                    *source_variant.get("examples", []),
                ]
            )
        )

        before = _numeric_children(target_variant)
        _merge_child_points(
            target_variant,
            source_variant,
        )
        # The cards of the side without numeric child have the variant but not
        # the number: they count as missing, which makes the child optional.
        for child_name, child in _numeric_children(target_variant).items():
            for side in (before, _numeric_children(source_variant)):
                if child_name not in side:
                    child["missing_observations"] = child.get("missing_observations", 0) + 1

    _merge_child_points(target, source)
    _merge_statistics(target, source)


def _numeric_children(variant: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        child["name"]: child
        for child in variant.get("child_points", [])
        if (child.get("statistics") or {}).get("numeric_minimum") is not None
    }


# Points whose numeric components are *omitted* by Phase 2 when they are always
# zero (a mana-cost component that never occurs in the expansion). For them an
# absent component means "constant 0", so merging must lower its minimum to 0:
# otherwise a component that is constant 1 in one expansion would force 1..1 in
# the global model and reject every card without that symbol.
ZERO_WHEN_ABSENT = frozenset({"mana_cost"})


def _lower_minimum_to_zero(point: dict[str, Any]) -> None:
    statistics = point.get("statistics")
    if isinstance(statistics, dict) and statistics.get("numeric_minimum") is not None:
        statistics["numeric_minimum"] = min(statistics["numeric_minimum"], 0)


def _merge_child_points(
    target: dict[str, Any],
    source: Mapping[str, Any],
) -> None:
    """Merge nested variation points by name."""
    target_children = target.setdefault("child_points", [])
    source_children = source.get("child_points", [])

    if not isinstance(source_children, list):
        return

    children_by_name = {
        child["name"]: child
        for child in target_children
    }

    for source_child in source_children:
        name = source_child["name"]

        if name not in children_by_name:
            copied = deepcopy(source_child)
            if target.get("name") in ZERO_WHEN_ABSENT:
                _lower_minimum_to_zero(copied)
            target_children.append(copied)
            children_by_name[name] = copied
        else:
            _merge_variation_point(
                children_by_name[name],
                source_child,
            )

    if target.get("name") in ZERO_WHEN_ABSENT:
        present = {child.get("name") for child in source_children}
        for child in target_children:
            if child.get("name") not in present:
                _lower_minimum_to_zero(child)


def _merge_statistics(
    target: dict[str, Any],
    source: Mapping[str, Any],
) -> None:
    """Merge numeric, special-value and cardinality statistics."""
    target_statistics = target.setdefault("statistics", {})
    source_statistics = source.get("statistics", {})

    if not isinstance(source_statistics, Mapping):
        return

    for key, operation in (
        ("numeric_minimum", min),
        ("numeric_maximum", max),
        ("minimum_cardinality", min),
        ("maximum_cardinality", max),
    ):
        source_value = source_statistics.get(key)

        if source_value is None:
            continue

        target_value = target_statistics.get(key)

        if target_value is None:
            target_statistics[key] = source_value
        else:
            target_statistics[key] = operation(
                target_value,
                source_value,
            )

    # One expansion with halves (Un-sets) is enough for the union to admit them.
    if source_statistics.get("half_values"):
        target_statistics["half_values"] = True

    target_special = target_statistics.setdefault("special_values", [])
    source_special = source_statistics.get("special_values", [])

    if isinstance(source_special, list):
        target_statistics["special_values"] = list(
            dict.fromkeys([*target_special, *source_special])
        )
