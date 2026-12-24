"""Mapping of Scryfall objects to the project's columns."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import scryfall_fixtures as F  # noqa: E402

from mtg_variability.extraction.scryfall.mapper import (  # noqa: E402
    card_to_attributes, collector_key, expansion_order_key, is_game_card, set_to_expansion,
)
from mtg_variability.extraction.scryfall.options import ScryfallOptions  # noqa: E402
from mtg_variability.transformers.transformers import ALL_CARD_PROPERTIES  # noqa: E402


def test_every_csv_column_is_produced():
    for sample in (F.SERRA_ANGEL, F.FIRE_ICE, F.DELVER, F.PLAINS):
        assert set(card_to_attributes(sample)) == set(ALL_CARD_PROPERTIES)


def test_single_faced_card_keeps_the_phase2_formats():
    row = card_to_attributes(F.SERRA_ANGEL)

    assert row["type"] == "Creature \u2014 Angel"
    assert row["cmc"] == "5.0"                      # float text, like before
    assert row["colors"] == "['W']"                 # python-list text
    assert row["rarity"] == "Uncommon"
    assert row["border"] == "black"
    assert row["set"] == "LEA" and row["number"] == "40"
    assert row["keywords"] == "['Flying', 'Vigilance']"


def test_colorless_and_costless_values_are_empty_text():
    row = card_to_attributes(F.PLAINS)

    assert row["colors"] == "" and row["mana_cost"] == ""
    assert row["supertypes"] == "['Basic']" and row["subtypes"] == "['Plains']"


def test_split_card_keeps_combined_cost_and_joins_face_text():
    row = card_to_attributes(F.FIRE_ICE)

    assert row["mana_cost"] == "{1}{R} // {1}{U}" and row["cmc"] == "4.0"
    assert row["type"] == "Instant" and row["type_line_full"] == "Instant // Instant"
    assert "divided as you choose" in row["text"] and "Draw a card." in row["text"]
    assert row["names"] == "['Fire', 'Ice']"


def test_transform_card_takes_cost_and_power_from_the_front_face():
    row = card_to_attributes(F.DELVER)

    assert row["mana_cost"] == "{U}" and row["cmc"] == "1.0"
    assert row["power"] == "1" and row["toughness"] == "1"
    assert row["colors"] == "['U']"
    assert row["type"] == "Creature \u2014 Human Wizard"
    assert "transform Delver" in row["text"] and "Flying" in row["text"]


def test_adventure_uses_the_creature_as_front_face():
    row = card_to_attributes(F.BONECRUSHER)

    assert row["type"] == "Creature \u2014 Giant" and row["mana_cost"] == "{2}{R}"
    assert row["cmc"] == "3.0" and "Damage can't be prevented" in row["text"]


def test_faces_are_separated_and_keep_their_position():
    def card(layout, *texts):
        return card_to_attributes({**F.DELVER, "layout": layout, "card_faces": [{"oracle_text": t} for t in texts]})["text"]

    assert card("adventure", "Flying", "Draw a card.") == "Flying\n//\nDraw a card."
    assert card("transform", "", "Flying") == "\n//\nFlying"
    assert card("transform", "", "") == ""
    assert card("reversible_card", "Flying", "Flying") == "Flying"      # one card, printed twice


def test_planeswalker_loyalty_vanguard_modifiers_and_half_mana():
    assert card_to_attributes(F.JACE)["loyalty"] == "3"
    vanguard = card_to_attributes(F.VANGUARD)
    assert (vanguard["hand"], vanguard["life"]) == ("+1", "-1")
    little = card_to_attributes(F.LITTLE_GIRL)
    assert little["cmc"] == "0.5" and little["power"] == "1/2"


def test_non_game_objects_and_digital_cards_are_filtered_by_options():
    default = ScryfallOptions()

    assert not is_game_card(F.TOKEN, default) and not is_game_card(F.ART, default)
    assert is_game_card(F.SERRA_ANGEL, default) and is_game_card(F.DIGITAL, default)
    assert not is_game_card(F.DIGITAL, ScryfallOptions(include_digital=False))
    assert is_game_card(F.TOKEN, ScryfallOptions(include_tokens=True))
    assert not is_game_card({**F.SERRA_ANGEL, "lang": "ja"}, ScryfallOptions(languages=("en",)))


def test_set_mapping_upper_cases_codes_and_orders_chronologically():
    expansions = sorted((set_to_expansion(s) for s in F.SETS), key=expansion_order_key)

    assert [e.code for e in expansions][:3] == ["LEA", "PMEI", "TLEA"]   # same date: by code
    assert expansions[0].type == "core" and expansions[0].card_count == 295
    ymid = next(e for e in expansions if e.code == "YMID")
    assert ymid.digital is True and ymid.parent_set_code == "MID"


def test_collector_numbers_have_natural_order():
    numbers = ["10", "2", "10a", "1", "\u2605"]

    assert sorted(numbers, key=collector_key) == ["1", "2", "10", "10a", "\u2605"]


def test_defense_and_color_indicator_are_exported():
    battle = F.card(id="b", name="Invasion of X", type_line="Battle \u2014 Siege", defense="5", layout="battle")
    ancestral = F.card(id="c", name="Ancestral Vision", mana_cost="", cmc=0.0, type_line="Sorcery", color_indicator=["U"], colors=["U"])
    dfc = F.card(id="d", layout="transform", name="Front // Back", cmc=2.0, type_line="Creature // Creature", card_faces=[
        {"name": "Front", "type_line": "Creature", "mana_cost": "{1}{U}"},
        {"name": "Back", "type_line": "Creature", "color_indicator": ["U"], "colors": ["U"]}])

    assert card_to_attributes(battle)["defense"] == "5"
    assert card_to_attributes(ancestral)["color_indicator"] == "['U']"
    assert card_to_attributes(F.SERRA_ANGEL)["defense"] == "" and card_to_attributes(F.SERRA_ANGEL)["color_indicator"] == ""
    assert card_to_attributes(dfc)["color_indicator"] == ""      # the indicator belongs to the back face


def test_only_split_cards_combine_the_cost_of_their_parts():
    """CR 202.3d (split) and 716.4 / 721.4 / 723.4 (adventure, omen, preparation)."""
    faces = [{"name": "A", "type_line": "Creature", "mana_cost": "{1}{R}"},
             {"name": "B", "type_line": "Sorcery", "mana_cost": "{R}"}]
    prepare = F.card(id="p", layout="prepare", name="A // B", mana_cost="{1}{R} // {R}", cmc=2.0, card_faces=faces)
    no_cost = F.card(id="n", layout="adventure", name="A // B", mana_cost="{R}", cmc=0.0,
                     card_faces=[{**faces[0], "mana_cost": ""}, faces[1]])

    assert card_to_attributes(prepare)["mana_cost"] == "{1}{R}"
    assert card_to_attributes(no_cost)["mana_cost"] == ""       # not the cost of the other part


def test_reversible_cards_take_the_mana_value_of_the_front_face():
    card = F.card(id="r", layout="reversible_card", name="A // A", card_faces=[
        {"name": "A", "type_line": "Instant", "mana_cost": "{2}{W}", "cmc": 3.0, "colors": ["W"]}] * 2)
    del card["cmc"]
    card.pop("mana_cost", None)

    row = card_to_attributes(card)

    assert (row["mana_cost"], row["cmc"], row["colors"]) == ("{2}{W}", "3.0", "['W']")
