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
