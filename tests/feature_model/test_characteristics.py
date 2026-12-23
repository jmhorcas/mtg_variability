"""Loyalty, defense, hand/life modifier and color indicator in the models."""

import pytest
from flamapy.metamodels.configuration_metamodel.models.configuration import Configuration
from flamapy.metamodels.z3_metamodel.operations import Z3SatisfiableConfiguration
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3
from fm_helpers import categorical, numeric, spec

from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.validation import CardConfigurationEncoder
from mtg_variability.variability.extractors import NumericExtractor
from mtg_variability.variability.numbers import split_number


def with_specials(name, low, high, specials, **stats):
    point = numeric(name, low, high, missing=5)
    point["statistics"] = {"numeric_minimum": low, "numeric_maximum": high, "special_values": specials, **stats}
    return point


TYPE = {
    "name": "type", "category": "functional", "total_observations": 10, "missing_observations": 0,
    "child_points": [{
        "name": "card_types", "category": "functional", "total_observations": 10, "missing_observations": 0,
        "variants": [{"name": n, "occurrences": 1} for n in ("Creature", "Planeswalker", "Battle", "Vanguard")],
        "statistics": {"minimum_cardinality": 1, "maximum_cardinality": 1},
    }],
}
SPEC = spec(
    TYPE,
    with_specials("loyalty", 2, 7, ["X"]),
    numeric("defense", 4, 6, missing=8),
    numeric("hand_modifier", -2, 2, missing=8),
    numeric("life_modifier", -10, 5, missing=8),
    categorical("color_indicator", ["U", "B"], missing=8),
    categorical("color_identity", ["U", "B"], missing=3),
)


@pytest.fixture
def model(template):
    return FeatureModelBuilder(template).build(SPEC)


def names(model):
    return {f.name for f in model.get_features()}


def accepts(model, selected):
    config = {f.name: False for f in model.get_features()}   # numeric ones too: absent = free for Z3
    config.update(selected)
    op = Z3SatisfiableConfiguration()
    op.set_configuration(Configuration(config))
    return op.execute(FmToZ3(model).transform()).get_result()


def test_loyalty_is_an_integer_or_a_symbolic_value(model):
    loyalty = model.get_feature_by_name("Loyalty")

    assert loyalty.is_abstract
    assert {c.name for c in loyalty.get_children()} == {"Loyalty value", "Loyalty X"}
    relation = loyalty.get_relations()[0]
    assert (relation.card_min, relation.card_max) == (1, 1)             # alternative


def test_plain_numeric_characteristics_are_single_integers_with_signed_bounds(model):
    assert model.get_feature_by_name("Defense").is_numerical()
    hand = model.get_feature_by_name("Hand Modifier")

    assert hand.is_numerical()
    assert any("-2" in c.ast.pretty_str() for c in model.get_constraints())


def test_color_indicator_is_modeled_with_named_colors(model):
    assert {"Color Indicator", "Color Indicator Blue", "Color Indicator Black"} <= names(model)


def test_documentation_comes_from_the_rules(model):
    rules = {n: {a.name: a.default_value for a in model.get_feature_by_name(n).get_attributes()}.get("rule")
             for n in ("Loyalty", "Defense", "Hand Modifier", "Life Modifier", "Color Indicator")}

    assert rules == {"Loyalty": "209.1", "Defense": "210.1", "Hand Modifier": "211.1",
                     "Life Modifier": "212.1", "Color Indicator": "204.1"}


BASE = {"MTG Card": True, "Type Line": True, "Card Types": True, "Layout": True, "Colors": True,
        "Mana Value": 0}


def test_loyalty_belongs_to_planeswalkers_and_every_planeswalker_has_it(model):
    pw = {**BASE, "Planeswalker": True, "Loyalty": True}

    assert accepts(model, {**pw, "Loyalty value": 4})
    assert accepts(model, {**pw, "Loyalty X": True})
    assert not accepts(model, {**BASE, "Planeswalker": True})                       # no loyalty
    assert not accepts(model, {**BASE, "Creature": True, "Loyalty": True, "Loyalty value": 4})


def test_defense_and_vanguard_modifiers_follow_their_card_type(model):
    assert accepts(model, {**BASE, "Battle": True, "Defense": 5})
    assert not accepts(model, {**BASE, "Battle": True})
    assert not accepts(model, {**BASE, "Creature": True, "Defense": 5})
    vanguard = {**BASE, "Vanguard": True}
    assert accepts(model, {**vanguard, "Hand Modifier": -1, "Life Modifier": 3})
    assert not accepts(model, {**vanguard, "Hand Modifier": 1})                      # life modifier missing
    assert not accepts(model, {**BASE, "Creature": True, "Life Modifier": 3})


def test_color_indicator_colors_enter_the_color_identity(model):
    base = {**BASE, "Creature": True, "PowerToughness": True,       # a creature has power/toughness (208.1)
            "Color Indicator": True, "Color Indicator Blue": True}

    assert not accepts(model, base)
    assert accepts(model, {**base, "Color Identity": True, "Color Identity Blue": True})


def test_the_validator_encodes_the_new_parts(model):
    encoder = CardConfigurationEncoder(model)

    pw = encoder.selection({"type": "Legendary Planeswalker \u2014 Jace", "loyalty": "3"})
    x = encoder.selection({"type": "Planeswalker", "loyalty": "X"})
    battle = encoder.selection({"type": "Battle \u2014 Siege", "defense": "5"})
    vanguard = encoder.selection({"type": "Vanguard", "hand": "-1", "life": "+3"})
    indicator = encoder.selection({"type": "Creature", "color_indicator": "['U']"})

    assert pw["Loyalty value"] == 3 and x["Loyalty X"] is True
    assert battle["Defense"] == 5
    assert (vanguard["Hand Modifier"], vanguard["Life Modifier"]) == (-1, 3)
    assert "Color Indicator Blue" in indicator


def test_extractors_read_signed_and_symbolic_values():
    cards = [{"name": "A", "hand": "+1"}, {"name": "B", "hand": "-2"}, {"name": "C", "hand": "0"}, {"name": "D", "hand": ""}]
    (point,) = NumericExtractor("hand", point_name="hand_modifier").extract(cards)
    (loyalty,) = NumericExtractor("loyalty").extract([{"name": "J", "loyalty": "3"}, {"name": "N", "loyalty": "X"}])

    assert (point.statistics.numeric_minimum, point.statistics.numeric_maximum) == (-2, 1)
    assert point.missing_observations == 1
    assert loyalty.statistics.special_values == ("X",)


@pytest.mark.parametrize("raw", ["\u22121", "\u20131", "-1"])
def test_typographic_minus_signs_are_numbers(raw):
    assert split_number(raw).integer == -1
