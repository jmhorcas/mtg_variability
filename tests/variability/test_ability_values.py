"""Numbers of abilities: ``Scry 3``, ``Toxic 1``, ``draw two cards``."""

import pytest

from mtg_variability.rules import ComprehensiveRules
from mtg_variability.variability.extractors import TextRulesExtractor
from mtg_variability.variability.text_rules import TextRuleClassifier


@pytest.fixture(scope="module")
def classifier(rules_file):
    return TextRuleClassifier.from_rules(ComprehensiveRules.from_file(rules_file))


def test_numeric_keywords_come_from_the_rules(rules_file):
    names = set(ComprehensiveRules.from_file(rules_file).numeric_keywords())
    assert {"Scry", "Surveil", "Toxic", "Crew", "Suspend", "Amass"} <= names
    assert not {"Flying", "Ward", "Equip", "Destroy"} & names


@pytest.mark.parametrize(("text", "variant", "numbers"), [
    ("Scry 3.", "Scry", {3}),
    ("Scry X.", "Scry", set()),
    ("Amass Orcs 2.", "Amass", {2}),
    ("Draw a card.", "Draw", {1}),
    ("Draw two cards.", "Draw", {2}),
    ("Draw that many cards.", "Draw", set()),
    ("Create a number of 1/1 white Soldier creature tokens.", "Create", set()),
    ("Draw one or more cards.", "Draw", set()),
    ("~ deals 4 damage to any target.", "Deal damage", {4}),
    ("~ deals 2½ damage to any target.", "Deal damage", set()),
    ("Target player loses 1,000 life.", "Lose life", {1000}),
    ("Target player mills twenty cards.", "Mill", {20}),
    ("Create three 1/1 white Soldier creature tokens.", "Create", {3}),
    ("Put two +1/+1 counters on target creature.", "Put counters", {2}),
    ("~ deals 1 damage to you. If you do, it deals 4 damage instead.", "Deal damage", {1, 4}),
])
def test_number_of_an_effect(classifier, text, variant, numbers):
    ability = classifier.classify(text, "", "Sorcery").categories["spell_abilities"]
    assert variant in ability.groups["spell_effect"]
    assert ability.values["spell_effect"].get(variant, {}).get("value", set()) == numbers


def test_number_of_a_keyword_ability(classifier):
    profile = classifier.classify("Flying, toxic 2\nSuspend 4—{1}{U}\nWard {3}", "", "Creature")
    assert profile.keywords == {"Flying", "Toxic", "Suspend", "Ward"}
    assert profile.keyword_values == {
        "Toxic": {"value": {2}}, "Suspend": {"value": {4}, "mana_value": {2}}, "Ward": {"mana_value": {3}},
    }


def _effects(classifier, texts):
    cards = [{"name": f"C{i}", "type": "Sorcery", "text": t} for i, t in enumerate(texts)]
    (point,) = TextRulesExtractor(classifier).extract(cards)
    spell = next(c for c in point.child_points if c.name == "spell_abilities")
    effects = next(c for c in spell.child_points if c.name == "spell_effect")
    return {v.name: v for v in effects.variants}


def test_value_point_has_range_and_cards_without_number(classifier):
    effects = _effects(classifier, ["Scry 1.", "Scry 3.", "Scry X.", "Destroy target creature."])
    (value,) = effects["Scry"].child_points
    assert (value.statistics.numeric_minimum, value.statistics.numeric_maximum) == (1, 3)
    assert value.missing_observations == 1
    assert effects["Destroy"].child_points == ()


def test_a_card_with_two_numbers_gets_the_largest(classifier):
    (value,) = _effects(classifier, ["~ deals 1 damage to you.\n~ deals 4 damage to any target."])["Deal damage"].child_points
    assert [v.name for v in value.variants] == ["4"]


@pytest.mark.parametrize(("line", "keyword", "costs"), [
    ("Kicker {1}{R}", "Kicker", {2}),
    ("Kicker {1}{G} and/or {2}{U}", "Kicker", {2, 3}),
    ("Equip {3}. This ability costs {1} less to activate for each artifact.", "Equip", {3}),
    ("Cycling {2/W}{B/P}", "Cycling", {3}),
    ("Cycling {X}{U}", "Cycling", set()),
    ("Unearth—Pay eight {E}.", "Unearth", set()),
    ("Ward—Discard a card.", "Ward", set()),
])
def test_mana_value_of_a_keyword_cost(classifier, line, keyword, costs):
    profile = classifier.classify(line, "", "Creature")
    assert keyword in profile.keywords
    assert profile.keyword_values.get(keyword, {}).get("mana_value", set()) == costs


def test_mana_value_of_an_activation_cost_and_of_a_cost_change(classifier):
    values = classifier.classify("{2}{R}, {T}: Draw a card.", "", "Creature").categories["activated_abilities"].values
    assert values["activation_cost"] == {"Mana payment": {"mana_value": {3}}}
    values = classifier.classify("Artifact spells you cast cost {1} less to cast.", "", "Creature").categories
    assert values["static_abilities"].values["static_pattern"]["Cost modification"] == {"mana_value": {1}}


@pytest.mark.parametrize(("text", "expected"), [
    ("Target creature gets +3/+3 until end of turn.", {"power_modifier": {3}, "toughness_modifier": {3}}),
    ("Target creature gets +2/\u22121 until end of turn.", {"power_modifier": {2}, "toughness_modifier": {-1}}),
    ("Target creature gets +X/+0 until end of turn.", {"toughness_modifier": {0}}),
    ("Target creature gets -X/-X until end of turn.", {}),
])
def test_power_and_toughness_modifiers(classifier, text, expected):
    ability = classifier.classify(text, "", "Instant").categories["spell_abilities"]
    assert ability.values["spell_effect"].get("Pump", {}) == expected


@pytest.mark.parametrize("enters", ["enters", "enters the battlefield"])
def test_current_and_former_wording_of_enters(classifier, enters):
    def replacement(text):
        return classifier.classify(text, "", "Land").categories["replacement_effects"]

    assert replacement(f"~ {enters} tapped.").groups["replacement_pattern"] == {"Enters tapped"}
    counters = replacement(f"~ {enters} with two +1/+1 counters on it.")
    assert counters.values["replacement_pattern"] == {"Enters with counters": {"value": {2}}}
    trigger = classifier.classify(f"When ~ {enters}, draw a card.", "", "Creature").categories
    assert set(trigger) == {"triggered_abilities"}
