
"""Transform extracted MTG data into persistence-ready records."""

from __future__ import annotations

import re
from typing import Any

from mtg_variability.extraction.models import Card, Expansion


# Column names consumed by Phase 2 (name, layout, mana_cost, cmc, colors,
# color_identity, type, text, power, toughness, rarity, border, watermark...)
# are the same as before the move from mtgsdk to Scryfall, so Phases 2-4 do not
# change. Scryfall-specific columns (keywords, oracle_id, type_line_full...) are
# added at the end.
ALL_CARD_PROPERTIES = (
    "name",
    "layout",
    "names",
    "mana_cost",
    "cmc",
    "colors",
    "color_identity",
    "type",
    "type_line_full",
    "supertypes",
    "subtypes",
    "rarity",
    "text",
    "flavor",
    "artist",
    "number",
    "power",
    "toughness",
    "loyalty",
    "watermark",
    "border",
    "hand",
    "life",
    "reserved",
    "release_date",
    "keywords",
    "produced_mana",
    "games",
    "frame",
    "full_art",
    "promo",
    "digital",
    "oracle_id",
    "set",
    "set_name",
    "set_type",
    "id",
)

EXPANSION_PROPERTIES = (
    "code",
    "name",
    "release_date",
    "block",
    "type",
    "parent_set_code",
    "digital",
    "card_count",
    "scryfall_id",
)


def is_base_number(number: str | None) -> bool:
    """Return whether a collector number contains only digits."""
    return number is not None and re.fullmatch(r"\d+", number) is not None


def clean_text(value: Any) -> Any:
    """Normalize line breaks and repeated whitespace in text values."""
    if not isinstance(value, str):
        return value

    return re.sub(
        r"\s+",
        " ",
        value.replace("\n", "\\n"),
    ).strip()


def extract_product_features_from_card(card: Card) -> dict[str, Any]:
    """Extract persistence-ready properties from an application Card."""
    return {
        prop: clean_text(card.attributes.get(prop))
        for prop in ALL_CARD_PROPERTIES
    }


def extract_expansion_info(expansion: Expansion) -> dict[str, Any]:
    """Extract persistence-ready properties from an application Expansion."""
    return {
        prop: getattr(expansion, prop, None)
        for prop in EXPANSION_PROPERTIES
    }
