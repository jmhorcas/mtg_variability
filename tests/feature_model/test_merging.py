"""Tests for specification merging."""

from mtg_variability.feature_model.merging import merge_specifications


def _spec(code, cards, low, high, variants, missing=0):
    return {
        "expansion_code": code,
        "expansion_name": code,
        "total_cards": cards,
        "variation_points": [
            {
                "name": "mana_value",
                "total_observations": cards,
                "missing_observations": missing,
                "variants": [{"name": v, "occurrences": 1, "examples": [v]} for v in variants],
                "statistics": {"numeric_minimum": low, "numeric_maximum": high},
            }
        ],
    }


def test_merge_unites_bounds_variants_and_counters():
    merged = merge_specifications(
        [_spec("A", 10, 1, 4, ["1", "4"], 1), _spec("B", 5, 0, 7, ["0", "4"], 2)]
    )
    point = merged["variation_points"][0]

    assert merged["expansion_code"] == "ALL_EXPANSIONS"
    assert merged["total_cards"] == 15
    assert point["total_observations"] == 15
    assert point["missing_observations"] == 3
    assert point["statistics"]["numeric_minimum"] == 0
    assert point["statistics"]["numeric_maximum"] == 7
    assert sorted(v["name"] for v in point["variants"]) == ["0", "1", "4"]


def test_merge_does_not_mutate_inputs():
    first = _spec("A", 10, 1, 4, ["1"])
    merge_specifications([first, _spec("B", 5, 0, 7, ["0"])])

    assert first["total_cards"] == 10
    assert len(first["variation_points"][0]["variants"]) == 1


def test_merge_requires_at_least_one_specification():
    import pytest

    with pytest.raises(ValueError):
        merge_specifications([])


def _cost(children):
    return {
        "expansion_code": "X", "expansion_name": "X", "total_cards": 3,
        "variation_points": [{
            "name": "mana_cost", "total_observations": 3, "missing_observations": 0,
            "child_points": [
                {"name": n, "total_observations": 3, "statistics": {"numeric_minimum": lo, "numeric_maximum": hi}}
                for n, lo, hi in children
            ],
        }],
    }


def _children(merged):
    point = merged["variation_points"][0]
    return {c["name"]: (c["statistics"]["numeric_minimum"], c["statistics"]["numeric_maximum"])
            for c in point["child_points"]}


def test_component_absent_in_one_expansion_means_constant_zero_there():
    """A component constant 1 in B and always 0 (omitted) in A must allow 0..1."""
    a = _cost([("generic", 0, 5)])
    b = _cost([("generic", 1, 2), ("other", 1, 1)])

    assert _children(merge_specifications([a, b])) == {"generic": (0, 5), "other": (0, 1)}
    assert _children(merge_specifications([b, a])) == {"generic": (0, 5), "other": (0, 1)}


def test_component_present_in_all_expansions_keeps_its_bounds():
    a = _cost([("generic", 1, 2)])
    b = _cost([("generic", 3, 4)])

    assert _children(merge_specifications([a, b])) == {"generic": (1, 4)}


def test_half_values_survive_the_merge_in_any_order():
    """Un-set halves were lost unless their expansion came first."""
    plain, halves = _spec("A", 10, 0, 7, ["1"]), _spec("UNH", 5, 0, 8, ["0.5"])
    halves["variation_points"][0]["statistics"]["half_values"] = True

    for order in ([plain, halves], [halves, plain]):
        assert merge_specifications(order)["variation_points"][0]["statistics"]["half_values"] is True
    assert "half_values" not in merge_specifications([plain, plain])["variation_points"][0]["statistics"]
