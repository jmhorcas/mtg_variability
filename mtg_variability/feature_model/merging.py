"""Merge per-expansion variability specifications into a global one.

Merge semantics (union of observed variability):

* variants and child points are united by name;
* numeric bounds and cardinalities widen (min of minima, max of maxima);
* ``occurrences`` keep the maximum, because the same Oracle card is printed
  in several expansions and summing would inflate counts;
* observation counters are summed.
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

        _merge_child_points(
            target_variant,
            source_variant,
        )

    _merge_child_points(target, source)
    _merge_statistics(target, source)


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
            target_children.append(copied)
            children_by_name[name] = copied
        else:
            _merge_variation_point(
                children_by_name[name],
                source_child,
            )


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

    target_special = target_statistics.setdefault("special_values", [])
    source_special = source_statistics.get("special_values", [])

    if isinstance(source_special, list):
        target_statistics["special_values"] = list(
            dict.fromkeys([*target_special, *source_special])
        )
