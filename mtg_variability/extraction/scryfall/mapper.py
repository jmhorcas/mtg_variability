"""Pure functions turning Scryfall JSON objects into the project's records.

Multi-face cards (split, transform, modal DFC, adventure, flip, meld...) are
a *single* object with a ``card_faces`` array; cost, Oracle text, power and
toughness are reported per face. The rules used here, so that Phases 2-4 keep
working on one row per card:

* ``type``, ``mana_cost``, ``power``, ``toughness``, ``loyalty``, ``colors``:
  the card's own value when Scryfall gives one, otherwise those of the **front
  face**. ``type_line_full`` keeps the complete type line.
* ``mana_cost``: only split cards combine the cost of their halves ("{1}{R} //
  {W}", with the total ``cmc``; CR 202.3d). Every other multi-face card has the
  cost of its front face: adventurer, omen and preparation cards have only their
  normal characteristics (CR 716.4, 721.4, 723.4), although Scryfall joins the
  cost of the inset spell to theirs.
* ``text``: the Oracle text of **all faces**, separated by a ``//`` line (``utils.faces``).
  Reversible cards have the same card on both sides: its text is written once.
* ``name``: the combined name ("Fire // Ice").
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from mtg_variability.extraction.models import Expansion
from mtg_variability.extraction.scryfall.options import ScryfallOptions
from mtg_variability.utils.faces import join_faces

# Objects that are not game cards (they are not part of any deck).
NON_GAME_LAYOUTS = frozenset({"token", "double_faced_token", "emblem", "art_series"})

SUPERTYPES = frozenset({"Basic", "Legendary", "Ongoing", "Snow", "World", "Elite", "Host"})
_DASHES = ("\u2014", "\u2013")


def _faces(card: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    faces = card.get("card_faces")
    return list(faces) if faces else []


def _non_empty_or_front(card: Mapping[str, Any], key: str) -> Any:
    """The card's own value; if empty or missing, the front face's.

    Scryfall reports cost, colors and power/toughness of transform / modal /
    adventure cards in ``card_faces`` (the card-level key is absent or empty).
    """
    value = card.get(key)
    if value not in (None, "", []):
        return value
    faces = _faces(card)
    fallback = faces[0].get(key) if faces else None
    return fallback if fallback not in (None, "") else (value if value is not None else "")


def _mana_cost(card: Mapping[str, Any]) -> str:
    """Printed mana cost, consistent with the mana value (see module docstring)."""
    faces = _faces(card)
    if faces and card.get("layout") != "split":
        return faces[0].get("mana_cost") or ""
    return _non_empty_or_front(card, "mana_cost")


def _list_text(values: Any) -> str:
    """Python-list text ("['W', 'U']"), empty when there is nothing."""
    return str(list(values)) if values else ""


def _oracle_text(card: Mapping[str, Any]) -> str:
    faces = _faces(card)
    if faces:
        parts = [f.get("oracle_text") or "" for f in faces]
        if card.get("layout") == "reversible_card" and len(set(parts)) == 1:
            return parts[0]
        return join_faces(parts)
    return card.get("oracle_text") or ""


def _type_parts(type_line: str) -> tuple[list[str], list[str]]:
    """Supertypes and subtypes of a (single face) type line, best effort.

    Multi-word subtypes ("Time Lord") are split by space; the columns are only
    informational (Phase 2 parses ``type`` with the taxonomy).
    """
    left, right = type_line, ""
    for dash in _DASHES:
        if f" {dash} " in type_line:
            left, right = type_line.split(f" {dash} ", 1)
            break
    supertypes = [w for w in left.split() if w in SUPERTYPES]
    return supertypes, right.split()


def _number(value: Any) -> str:
    return "" if value in (None, "") else f"{float(value)}"


def is_game_card(card: Mapping[str, Any], options: ScryfallOptions) -> bool:
    """Apply the user's filters (tokens, digital-only, language)."""
    if not options.include_tokens and card.get("layout") in NON_GAME_LAYOUTS:
        return False
    if not options.include_digital and card.get("digital"):
        return False
    if options.languages and card.get("lang", "en") not in options.languages:
        return False
    return True


def card_to_attributes(card: Mapping[str, Any]) -> dict[str, Any]:
    """Scryfall card object -> attributes in the project's column names."""
    faces = _faces(card)
    front = faces[0] if faces else card
    front_type = front.get("type_line") or card.get("type_line") or ""
    supertypes, subtypes = _type_parts(front_type)
    full_type = card.get("type_line") or " // ".join(f.get("type_line", "") for f in faces)
    rarity = (card.get("rarity") or "").replace("_", " ").title()

    return {
        "name": card.get("name"),
        "layout": card.get("layout"),
        "names": _list_text([f.get("name") for f in faces]),
        "mana_cost": _mana_cost(card),
        "cmc": _number(_non_empty_or_front(card, "cmc")),      # reversible cards: per face
        "colors": _list_text(_non_empty_or_front(card, "colors")),
        "color_identity": _list_text(card.get("color_identity")),
        "type": front_type,
        "type_line_full": full_type,
        "supertypes": _list_text(supertypes),
        "subtypes": _list_text(subtypes),
        "rarity": rarity,
        "text": _oracle_text(card),
        "flavor": front.get("flavor_text") or card.get("flavor_text") or "",
        "artist": card.get("artist") or front.get("artist") or "",
        "number": card.get("collector_number"),
        "power": _non_empty_or_front(card, "power") or "",
        "toughness": _non_empty_or_front(card, "toughness") or "",
        "loyalty": _non_empty_or_front(card, "loyalty") or "",
        "defense": _non_empty_or_front(card, "defense") or "",
        "color_indicator": _list_text(_non_empty_or_front(card, "color_indicator")),
        "watermark": front.get("watermark") or card.get("watermark") or "",
        "border": card.get("border_color") or "",
        "hand": card.get("hand_modifier") or "",
        "life": card.get("life_modifier") or "",
        "reserved": card.get("reserved"),
        "release_date": card.get("released_at") or "",
        "keywords": _list_text(card.get("keywords")),
        "produced_mana": _list_text(card.get("produced_mana")),
        "games": _list_text(card.get("games")),
        "frame": card.get("frame") or "",
        "full_art": card.get("full_art"),
        "promo": card.get("promo"),
        "digital": card.get("digital"),
        "oracle_id": card.get("oracle_id") or front.get("oracle_id") or "",
        "set": (card.get("set") or "").upper(),
        "set_name": card.get("set_name"),
        "set_type": card.get("set_type"),
        "id": card.get("id"),
    }


def set_to_expansion(item: Mapping[str, Any]) -> Expansion:
    """Scryfall set object -> :class:`Expansion` (code in upper case)."""
    return Expansion(
        code=str(item["code"]).upper(),
        name=item.get("name") or str(item["code"]).upper(),
        release_date=item.get("released_at"),
        block=item.get("block"),
        type=item.get("set_type"),
        parent_set_code=(item.get("parent_set_code") or "").upper() or None,
        digital=item.get("digital"),
        card_count=item.get("card_count"),
        scryfall_id=item.get("id"),
    )


def expansion_order_key(expansion: Expansion) -> tuple[str, str]:
    """Chronological order, ties broken by code so the order is deterministic."""
    return (expansion.release_date or "9999-12-31", expansion.code)


def collector_key(number: str | None) -> tuple[int, str]:
    """Natural order of collector numbers ("2" < "10" < "10a" < "★")."""
    digits = "".join(ch for ch in (number or "") if ch.isdigit())
    return (int(digits) if digits else 10**9, number or "")
