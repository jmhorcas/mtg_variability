"""Tests for the rules-text classifier and extractor."""

import pytest

from mtg_variability.variability.extractors import TextRulesExtractor
from mtg_variability.variability.text_rules import TextRuleClassifier

KEYWORDS = ["Flying", "First Strike", "Protection", "Cycling", "Equip", "Landwalk", "Haste"]


@pytest.fixture
def classifier():
    return TextRuleClassifier(KEYWORDS, ["Destroy", "Scry", "Investigate"])


def groups(profile, category):
    return profile.categories[category].groups


def test_keyword_line(classifier):
    profile = classifier.classify("Flying, first strike\nCycling {2}", "X", "Creature")

    assert profile.keywords == {"Flying", "First Strike", "Cycling"}
    assert profile.categories == {}


def test_keyword_like_sentence_is_not_a_keyword_line(classifier):
    profile = classifier.classify("Flying creatures you control get +1/+1.", "X", "Enchantment")

    assert profile.keywords == set()
    assert "static_abilities" in profile.categories


def test_triggered_ability_condition_and_effect(classifier):
    profile = classifier.classify(
        "Whenever Angel attacks, target creature gains flying until end of turn.",
        "Angel", "Creature",
    )

    assert groups(profile, "triggered_abilities")["trigger_condition"] == {"Attacks"}
    assert "Grant abilities" in groups(profile, "triggered_abilities")["triggered_effect"]


def test_activated_ability_cost_and_effect(classifier):
    profile = classifier.classify("{2}{R}, {T}, Sacrifice ~: ~ deals 3 damage to any target.", "Bomb", "Artifact")

    activated = groups(profile, "activated_abilities")
    assert activated["activation_cost"] == {"Mana payment", "Tap this permanent", "Sacrifice as a cost"}
    assert "Deal damage" in activated["activated_effect"]


def test_loyalty_ability_is_activated(classifier):
    profile = classifier.classify("+1: Draw a card.\n−3: Destroy target creature.", "PW", "Planeswalker")

    assert profile.categories["activated_abilities"].count == 2
    assert groups(profile, "activated_abilities")["activation_cost"] == {"Loyalty cost"}


def test_instant_text_is_a_spell_ability(classifier):
    profile = classifier.classify("Destroy target creature.", "Doom", "Instant")

    assert groups(profile, "spell_abilities")["spell_effect"] == {"Destroy"}


def test_replacement_effect(classifier):
    profile = classifier.classify("If a creature would die, exile it instead.", "X", "Enchantment")

    assert "Instead" in groups(profile, "replacement_effects")["replacement_pattern"]


def test_reminder_text_is_ignored(classifier):
    profile = classifier.classify("Flying (This creature can't be blocked except by creatures with flying.)", "X", "Creature")

    assert profile.keywords == {"Flying"}
    assert profile.categories == {}


def test_ability_word_is_recorded_and_stripped(classifier):
    profile = classifier.classify("Landfall — Whenever a land enters the battlefield under your control, draw a card.", "X", "Creature")

    assert profile.ability_words == {"Landfall"}
    assert "triggered_abilities" in profile.categories


def test_card_name_is_replaced(classifier):
    profile = classifier.classify("When Grizzly Bears enters the battlefield, draw a card.", "Grizzly Bears", "Creature")

    assert "Enters the battlefield" in groups(profile, "triggered_abilities")["trigger_condition"]


def _records():
    return [
        {"name": "A", "type": "Creature", "text": "Flying\\nWhen A enters the battlefield, draw a card."},
        {"name": "B", "type": "Instant", "text": "Destroy target creature."},
        {"name": "C", "type": "Land", "text": ""},
    ]


def test_extractor_builds_hierarchical_point(classifier):
    (point,) = TextRulesExtractor(classifier).extract(_records())
    by_name = {c.name: c for c in point.child_points}

    assert point.name == "text_rules"
    assert point.missing_observations == 1
    assert {"keyword_abilities", "triggered_abilities", "spell_abilities"} <= set(by_name)
    triggered = by_name["triggered_abilities"]
    assert triggered.missing_observations == 2  # B and the textless card
    names = {c.name for c in triggered.child_points}
    assert {"triggered_abilities_count", "trigger_condition", "triggered_effect"} <= names


def test_extractor_without_text_yields_nothing(classifier):
    assert TextRulesExtractor(classifier).extract([{"name": "A", "text": ""}]) == ()


@pytest.mark.parametrize("seed", range(5))
def test_card_name_with_comma_is_replaced_deterministically(classifier, seed):
    """The full name must be replaced before its short form."""
    text = "When Karrthus, Tyrant of Jund enters the battlefield, draw a card."

    profile = classifier.classify(text, "Karrthus, Tyrant of Jund", "Legendary Creature")

    assert groups(profile, "triggered_abilities")["trigger_condition"] == {
        "Enters the battlefield"
    }
