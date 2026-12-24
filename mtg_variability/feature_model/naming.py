"""Mapping from Phase 2 names to UVL feature names.

Centralised here so the builder, the variation-point strategies and the
constraint rules agree on every name (single source of truth).
"""

from __future__ import annotations

import re

COLORS = ("White", "Blue", "Black", "Red", "Green")

COLOR_SYMBOLS = {
    "W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green",
}

TOP_LEVEL = {
    "type": "Type Line",
    "layout": "Layout",
    "colors": "Colors",
    "color_identity": "Color Identity",
    "color_indicator": "Color Indicator",
    "mana_cost": "Mana Cost",
    "mana_value": "Mana Value",
    "loyalty": "Loyalty",
    "defense": "Defense",
    "hand_modifier": "Hand Modifier",
    "life_modifier": "Life Modifier",
    "power": "Power",
    "toughness": "Toughness",
    "rarity": "Rarity",
    "border": "Border",
    "watermark": "Watermark",
    "text_rules": "Text Rules",
}

COLOR_PREFIX = {
    "colors": "Color",
    "color_identity": "Color Identity",
    "color_indicator": "Color Indicator",
}

POWER_TOUGHNESS = "PowerToughness"


def top_level_name(source: str) -> str:
    """Feature name of a top-level variation point."""
    return TOP_LEVEL.get(source.strip(), source.strip())


def color_variant_name(source_point: str, symbol: str) -> str:
    """Feature name of a color variant, e.g. ``Color Identity White``."""
    text = symbol.strip()
    # Some expansions list "B", others "Black": normalize both spellings.
    color = COLOR_SYMBOLS.get(text.upper()) or (
        text.capitalize() if text.capitalize() in COLORS else text
    )
    prefix = COLOR_PREFIX.get(source_point, top_level_name(source_point))
    return f"{prefix} {color}"


def mana_component_name(source: str) -> str:
    """Feature name of a mana-cost component, e.g. ``White Mana``."""
    words = [w for w in re.split(r"[_:/\s]+", source.strip()) if w]
    head = " ".join(w.capitalize() if w.islower() else w for w in words)
    return f"{head} Mana" if len(words) == 1 or "symbol" not in source else head


_SPECIAL_TOKENS = (
    ("*", " Star "),
    ("+", " Plus "),
    ("-", " Minus "),
    ("\u00b2", " Squared "),
    ("\u221e", " Infinity "),
    ("?", " Unknown "),
)


def special_value_name(prefix: str, raw: str) -> str:
    """Feature name of a symbolic value, e.g. ``Power 1 Plus Star``.

    ``*`` -> Star, ``1+*`` -> 1 Plus Star, ``*+1`` -> Star Plus 1,
    ``7-*`` -> 7 Minus Star, ``\u221e`` -> Infinity, ``?`` -> Unknown.
    """
    text = raw.strip()
    for token, word in _SPECIAL_TOKENS:
        text = text.replace(token, word)
    return " ".join([prefix, *text.split()])


# --- text rules ------------------------------------------------------------

# The same pattern name can appear in several groups ("Enters as a copy" is
# both a static and a replacement pattern, "Destroy" an effect of triggered,
# activated and spell abilities). Every pattern group therefore gets a fixed
# prefix, so names are unique *by construction* and the builder and the
# validator never have to guess which feature a variant maps to
# ("Triggered Destroy", "Replacement Enters as a copy", "Cost Tap this permanent").
TEXT_EFFECT_PREFIX = {
    "trigger_condition": "Trigger",
    "triggered_effect": "Triggered",
    "activation_cost": "Cost",
    "activated_effect": "Activated",
    "static_pattern": "Static",
    "replacement_pattern": "Replacement",
    "spell_effect": "Spell",
    "mana_symbols": "Text Symbol",
}

TEXT_GROUPS_ABSTRACT = True


def snake_to_title(source: str) -> str:
    """``triggered_abilities_count`` -> ``Triggered Abilities Count``."""
    if "_" not in source and source[:1].isupper():
        return source
    return " ".join(word.capitalize() for word in source.split("_") if word)


def text_point_name(source: str) -> str:
    """Feature name of a point inside the text-rules subtree."""
    return TOP_LEVEL.get(source, snake_to_title(source))


def text_variant_name(group: str, variant: str) -> str:
    """Feature name of a variant of a text-rules group."""
    prefix = TEXT_EFFECT_PREFIX.get(group)
    return f"{prefix} {variant}" if prefix else variant


ABILITY_MEASURES = {
    "value": "Value",
    "mana_value": "Mana Value",
    "power_modifier": "Power Modifier",
    "toughness_modifier": "Toughness Modifier",
}


def ability_value_name(ability: str, measure: str = "value") -> str:
    """Feature name of a number of an ability, e.g. ``Ward Mana Value``."""
    return f"{ability} {ABILITY_MEASURES[measure]}"


def has_only_values(ability: str, children: list[str]) -> bool:
    """True if ``children`` are just the numbers of ``ability``: it is a leaf variant."""
    return bool(children) and set(children) <= {
        ability_value_name(ability, measure) for measure in ABILITY_MEASURES
    }


def text_collision_name(name: str) -> str:
    """Alternative name when a text variant collides with another feature."""
    return f"{name} (Ability)"
