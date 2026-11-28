"""Legacy card-type words and the current card type they stand for.

Old printings use words that Oracle replaced later. They must be read as the
current type, otherwise the card ends up with *no* card type at all:

* ``Tribal`` -> ``Kindred`` (rule 308).
* ``Summon`` -> ``Creature`` (pre-Mirage creature cards: "Summon Wolf").
* ``Interrupt`` -> ``Instant`` (pre-Sixth Edition).
"""

from __future__ import annotations

LEGACY_CARD_TYPES: dict[str, str] = {
    "tribal": "Kindred",
    "summon": "Creature",
    "interrupt": "Instant",
}


def canonical_card_type(word: str) -> str:
    """Return the current card type for a (possibly legacy) word."""
    return LEGACY_CARD_TYPES.get(word.casefold(), word)
