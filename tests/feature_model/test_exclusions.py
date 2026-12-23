"""exclude_features: variation points the user does not want in the models."""

import pytest
from fm_helpers import categorical, numeric, spec

from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.constraints.ast_helpers import feature_names
from mtg_variability.feature_model.settings import FeatureModelSettings
from mtg_variability.feature_model.validation import CardConfigurationEncoder


def multi(name, variants, low=1, high=2):
    return {"name": name, "category": "functional", "total_observations": 10, "missing_observations": 0,
            "variants": [{"name": v, "occurrences": 1} for v in variants],
            "statistics": {"minimum_cardinality": low, "maximum_cardinality": high}}


def category(name, groups):
    return {"name": name, "category": "functional", "total_observations": 10, "missing_observations": 3,
            "child_points": [{"name": f"{name}_count", "total_observations": 7,
                              "statistics": {"numeric_minimum": 1, "numeric_maximum": 3}}, *groups]}


SPEC = spec(
    numeric("mana_value", 0, 7),
    {"name": "mana_cost", "category": "functional", "total_observations": 10, "missing_observations": 2,
     "child_points": [numeric("generic", 0, 5), numeric("white", 0, 2)]},
    categorical("colors", ["W"], missing=3),
    categorical("color_identity", ["W"], missing=3),
    categorical("layout", ["normal"]),
    numeric("power", 0, 5, missing=3), numeric("toughness", 1, 6, missing=3),
    {"name": "text_rules", "category": "functional", "total_observations": 10, "missing_observations": 1,
     "child_points": [
         multi("keyword_abilities", ["Flying", "Haste"]),
         multi("ability_words", ["Landfall", "Raid"]),
         category("triggered_abilities", [multi("trigger_condition", ["Attacks", "Dies"]),
                                          multi("triggered_effect", ["Destroy", "Draw"])]),
     ]},
)


def names(model):
    return {f.name for f in model.get_features()}


def build(template, *exclude):
    return FeatureModelBuilder(template, exclude_features=exclude).build(SPEC)


def test_without_exclusions_everything_is_modeled(template):
    model = build(template)

    assert {"Layout", "Color Identity", "Mana Cost", "PowerToughness", "Text Rules", "Keyword Abilities"} <= names(model)


def test_ability_words_have_no_rules_meaning_so_they_are_not_functional(template):
    """CR 207.2c: ability words (and flavor words) have no special rules meaning."""
    functional = build(template)
    everything = FeatureModelBuilder(
        template, included_categories=("functional", "presentation")
    ).build(SPEC)

    assert "Ability Words" not in names(functional) and "Landfall" not in names(functional)
    assert {"Ability Words", "Landfall", "Raid"} <= names(everything)
    flag = next(a.default_value for a in everything.get_feature_by_name("Ability Words").get_attributes() if a.name == "gameplay")
    assert flag is False


def test_top_level_points_can_be_excluded(template):
    model = build(template, "Layout", "Color Identity")

    assert "Layout" not in names(model) and "Color Identity" not in names(model)
    assert "Color Identity White" not in names(model) and "normal" not in names(model)
    assert "Colors" in names(model)


def test_nested_points_can_be_excluded(template):
    model = build(template, "Keyword Abilities", "Triggered Abilities")

    assert {"Keyword Abilities", "Flying", "Triggered Abilities", "Trigger Condition", "Triggered Abilities Count"}.isdisjoint(names(model))
    assert "Text Rules" in names(model)


def test_excluding_a_point_never_leaves_constraints_that_mention_it(template):
    for excluded in (("Mana Cost",), ("Mana Value",), ("PowerToughness",), ("Text Rules",), ("Colors", "Color Identity")):
        model = build(template, *excluded)
        present = names(model)

        assert all(feature_names(c.ast.root) <= present for c in model.get_constraints()), excluded


def test_excluding_mana_cost_also_drops_the_derived_mana_value_rule(template):
    full, lean = build(template), build(template, "Mana Cost")

    assert len(lean.get_constraints()) < len(full.get_constraints())
    assert all("Mana Cost" not in feature_names(c.ast.root) for c in lean.get_constraints())


def test_unmatched_names_are_reported(template):
    builder = FeatureModelBuilder(template, exclude_features=["Layout", "Layuot"])
    builder.build(SPEC)

    assert builder.unmatched_exclusions == {"Layuot"}


def test_the_validator_ignores_excluded_parts_of_a_card(template):
    model = build(template, "Text Rules", "Layout")
    card = {"type": "Creature", "mana_cost": "{1}{W}", "cmc": "2.0", "layout": "normal",
            "text": "Flying\nWhenever it attacks, draw a card."}

    chosen = CardConfigurationEncoder(model).selection(card)       # must not raise

    assert "Text Rules" not in chosen and "Mana Value" in chosen or "Mana Value Standard" in chosen


def test_settings_precedence_cli_then_config_then_defaults():
    class Config:
        feature_model = {"include_categories": ["functional", "collection"], "exclude_features": ["Layout"]}

    assert FeatureModelSettings.resolve(Config()).exclude_features == ("Layout",)
    assert FeatureModelSettings.resolve(Config()).included_categories == ("functional", "collection")
    cli = FeatureModelSettings.resolve(Config(), ["presentation"], ["Colors"])
    assert (cli.included_categories, cli.exclude_features) == (("presentation",), ("Colors",))
    assert FeatureModelSettings.resolve(Config(), None, []).exclude_features == ()      # CLI can clear
    assert FeatureModelSettings.resolve(object()).included_categories == ("functional",)
