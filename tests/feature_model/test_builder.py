"""Tests for the template-based FeatureModelBuilder."""

import pytest

from mtg_variability.feature_model.builder import FeatureModelBuilder

from fm_helpers import categorical, numeric, spec


def _names(model):
    return {f.name for f in model.get_features()}


def _relation_min(model, name):
    feature = model.get_feature_by_name(name)
    relation = next(r for r in feature.parent.get_relations() if feature in r.children)
    return relation.card_min


def test_placeholder_is_replaced_and_keeps_template_annotations(template):
    model = FeatureModelBuilder(template).build(
        spec(numeric("mana_value", 0, 7))
    )

    feature = model.get_feature_by_name("Mana Value")

    assert feature.is_numerical()
    assert {a.name: a.default_value for a in feature.get_attributes()}["rule"] == "202.3"


def test_data_only_relaxes_mandatory_never_tightens_optional(template):
    builder = FeatureModelBuilder(template)

    complete = builder.build(
        spec(numeric("mana_value", 0, 7), numeric("defense", 3, 6))
    )
    with_missing = builder.build(spec(numeric("mana_value", 0, 7, missing=2)))

    assert _relation_min(complete, "Mana Value") == 1
    assert _relation_min(with_missing, "Mana Value") == 0
    # Defense is optional in the template: stays optional although every card has it.
    assert _relation_min(complete, "Defense") == 0


def test_characteristics_no_card_has_are_not_in_the_model(template):
    """Alpha has no planeswalkers: its model must not mention loyalty."""
    unobserved = {**numeric("loyalty", 0, 0, missing=10), "statistics": {}}
    model = FeatureModelBuilder(template).build(spec(numeric("mana_value", 0, 7), unobserved))

    assert _names(model) == {"MTG Card", "Mana Value"}


def test_excluding_an_unobserved_characteristic_is_not_reported_as_a_typo(template):
    builder = FeatureModelBuilder(template, exclude_features=("Loyalty", "Loyalti"))
    model = builder.build(spec(numeric("mana_value", 0, 7)))

    assert "Loyalty" not in _names(model)
    assert builder.unmatched_exclusions == {"Loyalti"}


def test_template_is_not_mutated(template):
    before = _names(template)

    FeatureModelBuilder(template).build(spec(numeric("mana_value", 0, 3)))

    assert _names(template) == before


def test_non_functional_points_are_pruned_by_default(template):
    model = FeatureModelBuilder(template).build(
        spec(categorical("rarity", ["Rare"], category="collection"))
    )

    assert "Rarity" not in _names(model)


def test_non_functional_points_can_be_included(template):
    model = FeatureModelBuilder(
        template, included_categories=("functional", "collection")
    ).build(spec(categorical("rarity", ["Rare", "Common"], category="collection")))

    assert {"Rarity", "Rare", "Common"} <= _names(model)


def test_color_symbols_are_named_and_unique_per_point(template):
    model = FeatureModelBuilder(template).build(
        spec(
            categorical("colors", ["W", "U"]),
            categorical("color_identity", ["W"]),
        )
    )

    assert {"Color White", "Color Blue", "Color Identity White"} <= _names(model)


def test_power_and_toughness_are_combined_under_power_toughness(template):
    model = FeatureModelBuilder(template).build(
        spec(numeric("power", 0, 5, missing=3), numeric("toughness", 1, 6, missing=3))
    )

    assert {"Power value", "Toughness value"} <= _names(model)
    power_value = model.get_feature_by_name("Power value")

    assert power_value.parent.name == "Power"
    assert power_value.parent.parent.name == "PowerToughness"


def test_rejects_unsupported_specification(template):
    with pytest.raises(ValueError):
        FeatureModelBuilder(template).build({"variation_points": "nope"})


def test_large_cardinality_groups_are_relaxed_for_the_solver():
    from flamapy.metamodels.fm_metamodel.models.feature_model import Feature
    from mtg_variability.feature_model.variation_points.cardinality import group_relation

    parent = Feature("G")
    children = [Feature(f"C{i}") for i in range(20)]

    relation, optional = group_relation(parent, children, 0, 2)

    assert (relation.card_min, relation.card_max) == (0, 2)
    assert optional is False


def test_small_cardinality_groups_stay_exact():
    from flamapy.metamodels.fm_metamodel.models.feature_model import Feature
    from mtg_variability.feature_model.variation_points.cardinality import group_relation

    relation, optional = group_relation(
        Feature("G"), [Feature(f"C{i}") for i in range(4)], 1, 2
    )

    assert (relation.card_min, relation.card_max) == (1, 2)
    assert optional is False


def test_color_symbols_and_names_are_merged(template):
    model = FeatureModelBuilder(template).build(
        spec(categorical("colors", ["B", "Black", "W"]))
    )

    assert {"Color Black", "Color White"} <= _names(model)


def test_relaxation_also_drops_lower_bounds_above_one():
    """[2..30] is as expensive for Z3 as [1..2]: it must become an ``or``."""
    from flamapy.metamodels.fm_metamodel.models.feature_model import Feature
    from mtg_variability.feature_model.variation_points.cardinality import group_relation

    relation, optional = group_relation(
        Feature("G"), [Feature(f"C{i}") for i in range(30)], 2, 8
    )

    assert (relation.card_min, relation.card_max) == (2, 8)
    assert optional is False
