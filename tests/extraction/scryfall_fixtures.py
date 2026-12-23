"""Realistic Scryfall payloads (shape documented at scryfall.com/docs/api/cards)."""

from __future__ import annotations


def card(**overrides):
    base = {
        "object": "card", "id": "id-0", "oracle_id": "o-0", "lang": "en", "layout": "normal",
        "name": "Test Card", "released_at": "1993-08-05", "mana_cost": "{1}", "cmc": 1.0,
        "type_line": "Artifact", "oracle_text": "", "colors": [], "color_identity": [],
        "keywords": [], "set": "lea", "set_name": "Limited Edition Alpha", "set_type": "core",
        "collector_number": "1", "rarity": "common", "border_color": "black", "frame": "1993",
        "digital": False, "promo": False, "full_art": False, "reserved": False, "games": ["paper"],
    }
    base.update(overrides)
    return base


SERRA_ANGEL = card(
    id="id-serra", name="Serra Angel", mana_cost="{3}{W}{W}", cmc=5.0, type_line="Creature \u2014 Angel",
    oracle_text="Flying, vigilance", power="4", toughness="4", colors=["W"], color_identity=["W"],
    keywords=["Flying", "Vigilance"], rarity="uncommon", collector_number="40",
    flavor_text="Take wing.", artist="Douglas Shuler", multiverse_ids=[123],
)

PLAINS = card(
    id="id-plains", name="Plains", mana_cost="", cmc=0.0, type_line="Basic Land \u2014 Plains",
    oracle_text="({T}: Add {W}.)", color_identity=["W"], produced_mana=["W"], collector_number="294",
)

FIRE_ICE = card(                      # split: combined cost and total cmc at card level
    id="id-fireice", layout="split", name="Fire // Ice", mana_cost="{1}{R} // {1}{U}", cmc=4.0,
    type_line="Instant // Instant", colors=["R", "U"], color_identity=["R", "U"], set="apc",
    collector_number="128", rarity="uncommon",
    card_faces=[
        {"name": "Fire", "mana_cost": "{1}{R}", "type_line": "Instant", "oracle_text": "Fire deals 2 damage divided as you choose among one or two targets."},
        {"name": "Ice", "mana_cost": "{1}{U}", "type_line": "Instant", "oracle_text": "Tap target permanent.\nDraw a card."},
    ],
)
FIRE_ICE.pop("oracle_text")

DELVER = card(                        # transform: cost/text/P&T only in the faces
    id="id-delver", layout="transform", name="Delver of Secrets // Insectile Aberration", mana_cost="", cmc=1.0,
    type_line="Creature \u2014 Human Wizard // Creature \u2014 Human Insect", set="isd", collector_number="51", rarity="common",
    card_faces=[
        {"name": "Delver of Secrets", "mana_cost": "{U}", "type_line": "Creature \u2014 Human Wizard", "power": "1", "toughness": "1", "colors": ["U"],
         "oracle_text": "At the beginning of your upkeep, look at the top card of your library. You may reveal that card. If an instant or sorcery card is revealed this way, transform Delver of Secrets."},
        {"name": "Insectile Aberration", "mana_cost": "", "type_line": "Creature \u2014 Human Insect", "power": "3", "toughness": "2", "colors": ["U"], "oracle_text": "Flying"},
    ],
)
DELVER.pop("oracle_text")

BONECRUSHER = card(                   # adventure: cmc is the creature's
    id="id-bone", layout="adventure", name="Bonecrusher Giant // Stomp", mana_cost="{2}{R} // {1}{R}", cmc=3.0,
    type_line="Creature \u2014 Giant // Instant \u2014 Adventure", colors=["R"], color_identity=["R"], set="eld", collector_number="115",
    rarity="rare", power="4", toughness="3",
    card_faces=[
        {"name": "Bonecrusher Giant", "mana_cost": "{2}{R}", "type_line": "Creature \u2014 Giant", "power": "4", "toughness": "3",
         "oracle_text": "Whenever Bonecrusher Giant becomes the target of a spell, Bonecrusher Giant deals 2 damage to that spell's controller."},
        {"name": "Stomp", "mana_cost": "{1}{R}", "type_line": "Instant \u2014 Adventure", "oracle_text": "Damage can't be prevented this turn. Stomp deals 2 damage to any target."},
    ],
)

JACE = card(id="id-jace", name="Jace Beleren", mana_cost="{1}{U}{U}", cmc=3.0, type_line="Legendary Planeswalker \u2014 Jace",
            oracle_text="+2: Each player draws a card.\n\u22121: Target player draws a card.", loyalty="3", colors=["U"], color_identity=["U"], set="lrw")

LITTLE_GIRL = card(id="id-lg", name="Little Girl", mana_cost="{HW}", cmc=0.5, type_line="Creature \u2014 Human Child", power="1/2",
                   toughness="1/2", colors=["W"], color_identity=["W"], set="unh", set_type="funny", collector_number="10")

VANGUARD = card(id="id-van", layout="vanguard", name="Serra Angel Avatar", mana_cost="", cmc=0.0, type_line="Vanguard",
                hand_modifier="+1", life_modifier="-1", set="pvan", set_type="vanguard")

TOKEN = card(id="id-tok", layout="token", name="Angel", type_line="Token Creature \u2014 Angel", set="tlea", set_type="token")
ART = card(id="id-art", layout="art_series", name="Serra Angel // Serra Angel", type_line="Card // Card", set="aunk")
DIGITAL = card(id="id-dig", name="A-Serra Angel", digital=True, type_line="Creature \u2014 Angel", power="4", toughness="4", set="ymid", set_type="alchemy")

SETS = [
    {"object": "set", "id": "s3", "code": "unh", "name": "Unhinged", "released_at": "2004-11-20", "set_type": "funny", "card_count": 140, "digital": False, "block": None},
    {"object": "set", "id": "s1", "code": "lea", "name": "Limited Edition Alpha", "released_at": "1993-08-05", "set_type": "core", "card_count": 295, "digital": False},
    {"object": "set", "id": "s2", "code": "leb", "name": "Limited Edition Beta", "released_at": "1993-10-04", "set_type": "core", "card_count": 302, "digital": False},
    {"object": "set", "id": "s9", "code": "tlea", "name": "Alpha Tokens", "released_at": "1993-08-05", "set_type": "token", "card_count": 3, "digital": False},
    {"object": "set", "id": "s8", "code": "pmei", "name": "Magazine Inserts", "released_at": "1993-08-05", "set_type": "memorabilia", "card_count": 5, "digital": False},
    {"object": "set", "id": "s7", "code": "ymid", "name": "Alchemy: Innistrad", "released_at": "2021-12-09", "set_type": "alchemy", "card_count": 30, "digital": True, "parent_set_code": "mid"},
]
