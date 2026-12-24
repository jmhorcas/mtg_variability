"""One fact of the text is one variant, and each face is read with its own type."""

import pytest

from mtg_variability.utils.faces import lacks_face_separator, split_faces
from mtg_variability.variability.text_rules import TextRuleClassifier


@pytest.fixture(scope="module")
def groups():
    classifier = TextRuleClassifier(
        ["Flying", "Double Strike"], ["Activate", "Cast", "Play", "Vote", "Double", "Exchange", "Meld"]
    )

    def classify(text, type_line="Creature", name="Card"):
        profile = classifier.classify(text, name, type_line)
        return {group: found for ability in profile.categories.values() for group, found in ability.groups.items()}

    return classify


@pytest.mark.parametrize("text, group, expected", [
    # effects
    ("{T}: Exile the top card of your library. You may play that card this turn.", "activated_effect", {"Exile", "Cast or play"}),
    ("{T}: Draw a card. Activate only as a sorcery.", "activated_effect", {"Draw"}),
    ("{T}: Draw a card. Activate only if you have exactly seven cards in hand.", "activated_effect", {"Draw"}),
    ("{T}: Draw a card. Any player may activate this ability.", "activated_effect", {"Draw"}),
    ("{T}: Target player can't activate abilities this turn.", "activated_effect", {"Restrict", "Activate"}),
    ("{T}: This creature gains double strike until end of turn.", "activated_effect", {"Grant abilities"}),
    ("{T}: Double target creature's power.", "activated_effect", {"Double"}),
    ("{T}: Gain control of target creature.", "activated_effect", {"Gain control"}),
    ("{T}: Exchange control of two target creatures.", "activated_effect", {"Exchange"}),
    ("{T}: You gain X life.", "activated_effect", {"Gain life"}),
    ("{T}: Return two target creatures to their owners' hands.", "activated_effect", {"Return to hand"}),
    ("{T}: This creature phases out.", "activated_effect", {"Phase out"}),
    ("When this creature enters, sacrifice it unless {R} was spent to cast it.", "triggered_effect", {"Sacrifice"}),
    ("When this creature enters, each player votes.", "triggered_effect", {"Vote or coin flip"}),
    # triggers
    ("At the beginning of combat on your turn, draw a card.", "trigger_condition", {"Beginning of combat"}),
    ("At the beginning of your draw step, you lose 1 life.", "trigger_condition", {"Beginning of draw step"}),
    ("When this Aura is put into a graveyard from the battlefield, draw a card.", "trigger_condition", {"Dies"}),
    ("When ~ is put into a graveyard from anywhere, draw a card.", "trigger_condition", {"Is put into a graveyard"}),
    ("Whenever one or more cards leave your graveyard, draw a card.", "trigger_condition", {"Cards change zone"}),
    ("Whenever a +1/+1 counter is put on this creature, draw a card.", "trigger_condition", {"Counter is placed"}),
    ("When the last counter is removed from this creature, draw a card.", "trigger_condition", {"Counters change"}),
    ("Whenever a creature with a +1/+1 counter on it dies, draw a card.", "trigger_condition", {"Dies"}),
    ("Whenever you discard one or more cards, draw a card.", "trigger_condition", {"Discards a card"}),
    # static and replacement
    ("Enchanted creature gets +2/+2.", "static_pattern", {"Aura or equipment bonus", "Modifies power and toughness"}),
    ("This creature can't be blocked.", "static_pattern", {"Restriction"}),
    ("Creatures you control get +1/+1.", "static_pattern", {"Affects other permanents", "Modifies power and toughness"}),
    ("Lands don't untap during their controllers' untap steps.", "static_pattern", {"Affects other permanents", "Restriction"}),
    ("If a creature would die, exile it instead.", "replacement_pattern", {"Instead"}),
])
def test_a_fact_is_one_variant(groups, text, group, expected):
    assert groups(text)[group] == expected


def test_tribal_lord_needs_a_creature_type(groups):
    assert "Tribal lord" in groups("Other Elves you control get +1/+1.")["static_pattern"]
    assert "Tribal lord" not in groups("Other creatures you control get +1/+1.")["static_pattern"]


def test_instructions_to_cast_a_spell_are_not_effects(groups):
    found = groups("As an additional cost to cast this spell, sacrifice a creature.\\nDraw two cards.", "Sorcery")

    assert found == {"static_pattern": {"Alternative or additional cost"}, "spell_effect": {"Draw"}}
    assert "Cost modification" in groups("This spell costs {1} less to cast.", "Instant")["static_pattern"]


def test_each_face_is_read_with_its_type(groups):
    text, types = "Equipped creature gets +1/+1.\n//\nDraw two cards.", "Artifact — Equipment // Sorcery — Adventure"
    assert groups(text, types)["spell_effect"] == {"Draw"}
    assert "static_pattern" in groups(text, types)

    back_land = groups("Draw a card.\n//\nThis land enters tapped.", "Sorcery // Land")
    assert back_land == {"spell_effect": {"Draw"}, "replacement_pattern": {"Enters tapped"}}


def test_faces_and_old_files():
    assert split_faces("\n//\nFlying", "Creature // Sorcery") == [("", "Creature"), ("Flying", "Sorcery")]
    assert split_faces("Flying", "Creature // Sorcery") == [("Flying", "Creature")]

    record = {"text": "Flying\\nDraw a card.", "type_line_full": "Creature // Sorcery", "layout": "adventure"}
    assert lacks_face_separator(record)
    assert not lacks_face_separator({**record, "text": "Flying\\n//\\nDraw a card."})
    assert not lacks_face_separator({**record, "layout": "reversible_card"})
    assert not lacks_face_separator({**record, "type_line_full": "Creature"})


# -- one ability written in several lines ------------------------------------


@pytest.fixture(scope="module")
def classify():
    classifier = TextRuleClassifier(["Flying", "Spree", "Level Up", "Station"])
    return lambda text, type_line: classifier.classify(text, "Card", type_line)


def abilities(profile):
    return {name: ability.count for name, ability in profile.categories.items()}


@pytest.mark.parametrize("text", [
    "Choose one —\n• Destroy target creature.\n• Draw two cards.",
    "Spree\n+ {1} — Destroy target creature.\n+ {2}{R} — Draw two cards.",
    "Choose up to five {P} worth of modes.\n{P} — Destroy target creature.\n{P}{P} — Draw two cards.",
    "Roll a d20.\n1—9 | Destroy target creature.\n10+ | Draw two cards.",
])
def test_modes_and_die_results_belong_to_one_ability(classify, text):
    profile = classify(text, "Sorcery")
    spell = profile.categories["spell_abilities"]

    assert abilities(profile) == {"spell_abilities": 1}
    assert {"Destroy", "Draw"} <= spell.groups["spell_effect"]
    assert spell.values["spell_effect"]["Draw"] == {"value": {2}}


def test_modes_of_triggered_and_activated_abilities(classify):
    profile = classify("When ~ enters, choose one —\n• Draw a card.\n{T}: Choose one —\n• You gain 1 life.", "Creature")

    assert abilities(profile) == {"triggered_abilities": 1, "activated_abilities": 1}
    assert profile.categories["triggered_abilities"].groups["triggered_effect"] == {"Choose", "Draw"}
    assert profile.categories["activated_abilities"].groups["activated_effect"] == {"Choose", "Gain life"}


def test_named_choices_are_abilities_of_their_own(classify):
    text = "As ~ enters, choose Khans or Dragons.\n• Khans — At the beginning of your upkeep, draw a card.\n• Dragons — Flying"
    profile = classify(text, "Enchantment")

    assert abilities(profile) == {"replacement_effects": 1, "triggered_abilities": 1}
    assert profile.keywords == {"Flying"} and not profile.ability_words


def test_level_and_station_symbols(classify):
    level = classify("Level up {2}\nLEVEL 1-4\n1/4\nFlying\nLEVEL 5+\n2/5", "Creature")
    assert abilities(level) == {"static_abilities": 2} and level.keywords == {"Level Up", "Flying"}

    station = classify("Station\n8+ | Flying\n12+ | {T}: Draw a card.", "Artifact — Spacecraft")
    assert station.keywords == {"Station", "Flying"} and abilities(station) == {"activated_abilities": 1}


def test_prevention_is_a_replacement_effect(classify):
    profile = classify("If a source would deal damage to you, prevent 1 of that damage.", "Enchantment")
    assert profile.categories["replacement_effects"].groups["replacement_pattern"] == {"Prevention"}


# -- keywords ------------------------------------------------------------------


@pytest.fixture(scope="module")
def keywords():
    names = ["Flying", "Ward", "Escape", "Cycling", "Protection", "Enchant", "Boast", "Crew", "Firebending", "Craft"]
    return lambda text: TextRuleClassifier(names).classify(text, "Card", "Creature")


@pytest.mark.parametrize("text, expected", [
    ("Escape—{2}{U}, Exile five other cards from your graveyard.", {"Escape"}),
    ("Ward—Pay 7 life.", {"Ward"}),
    ("Flying, ward—{2}, Pay 2 life.", {"Flying", "Ward"}),
    ("Plainscycling {2}", {"Cycling"}),
    ("Basic landcycling {1}{G}", {"Cycling"}),
    ("Protection from Vampires, from Werewolves, and from Zombies", {"Protection"}),
    ("Enchant artifact, creature, or planeswalker", {"Enchant"}),
    ("Crew 1. Activate only once each turn.", {"Crew"}),
    ("Firebending X, where X is this creature's power.", {"Firebending"}),
    ("Craft with two creatures {5}{B}", {"Craft"}),
])
def test_a_line_of_keywords_has_nothing_else(keywords, text, expected):
    profile = keywords(text)
    assert profile.keywords == expected and not profile.categories


def test_a_keyword_can_introduce_an_ability(keywords):
    profile = keywords("Boast — {1}: Draw a card.")
    assert profile.keywords == {"Boast"} and profile.keyword_values["Boast"] == {"mana_value": {1}}
    assert profile.categories["activated_abilities"].groups["activated_effect"] == {"Draw"}


def test_a_quoted_ability_is_not_an_activated_ability_of_the_card(keywords):
    assert set(keywords('Creatures you control have "{T}: Add {G}."').categories) == {"static_abilities"}
