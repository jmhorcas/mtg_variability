"""Numbers of an ability: ``Scry 3``, ``Ward {2}``, ``gets +2/-1``.

An ability can have several numbers, each one a *measure*:

* ``value``: the parameter of a keyword that the Comprehensive Rules define with
  one ("Scry N", see :meth:`ComprehensiveRules.numeric_keywords`), or an amount of
  damage, life, cards, tokens or counters (``QUANTITIES``);
* ``mana_value``: mana value of a cost, of a keyword (``Ward {2}``, ``Kicker {1}{R}``)
  or of an activated ability, or of a cost change (``costs {1} less``);
* ``power_modifier`` and ``toughness_modifier``: the two sides of ``+2/-1``.

Only fixed numbers count. ``X``, "that many" or "equal to..." have no value of
their own: the ability is then observed without a number.
"""

from __future__ import annotations

import re

VALUE = "value"
MANA_VALUE = "mana_value"
POWER_MODIFIER = "power_modifier"
TOUGHNESS_MODIFIER = "toughness_modifier"

# measure -> numbers stated by an ability
Numbers = dict[str, set[int]]

_WORDS = {
    word: value
    for value, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(), start=1)
} | {"a": 1, "an": 1, "another": 1}

# "1,000" is one number; "2½" and "1/1" are not whole amounts.
_DIGITS = r"\d{1,3}(?:,\d{3})+(?!\d)|\d+"
_NUMBER = rf"(?P<n>(?:{_DIGITS})(?![\d½/])|\b(?:{'|'.join(_WORDS)})\b(?! (?:or more|number)\b))"
_UP_TO = r"(?:up to )?"


def _quantity(regex: str) -> re.Pattern[str]:
    return re.compile(regex.replace("{n}", _UP_TO + _NUMBER), re.I)


# Same names as the entries of the pattern catalogs (EFFECTS, ACTIVATION_COSTS,
# REPLACEMENT_PATTERNS) they give a value to.
QUANTITIES: dict[str, re.Pattern[str]] = {
    name: _quantity(regex)
    for name, regex in {
        "Deal damage": r"\bdeals? (?:exactly )?{n} (?:\w+ )?damage\b",
        "Prevent damage": r"\bprevent (?:the (?:next|first) )?{n} (?:\w+ )?(?:of that )?damage\b",
        "Gain life": r"\bgains? {n} life\b",
        "Lose life": r"\bloses? {n} life\b",
        "Pay life": r"\bpay {n} life\b",
        "Draw": r"\bdraws? {n} (?:additional )?cards?\b",
        "Discard": r"\bdiscards? {n} (?:[\w-]+ ){0,2}?cards?\b",
        "Mill": r"\bmills? {n} cards?\b",
        "Create": r"\bcreates? {n} (?=[^.]*\btokens?\b)",
        "Put counters": r"\bputs? {n} (?:additional )?(?:[^\s.]+ ){0,2}?counters?\b",
        "Remove counters": r"\bremoves? {n} (?:[^\s.]+ ){0,2}?counters?\b",
        "Enters with counters": r"\bwith {n} (?:additional )?(?:[^\s.]+ ){0,2}?counters?\b",
    }.items()
}


def keyword_quantity(name: str) -> re.Pattern[str]:
    """``Scry 2``, ``scries 2`` or, with a subtype in between, ``Amass Orcs 2``."""
    stem = re.escape(name[:-1]) + "(?:y|ies)" if name.endswith("y") else re.escape(name) + "(?:s|es)?"
    return re.compile(rf"\b{stem} (?:[a-z]+ )?(?P<n>(?:{_DIGITS})(?![\d½/]))", re.I)


def find_values(regex: re.Pattern[str], text: str) -> set[int]:
    """Fixed numbers stated by ``regex`` in ``text``."""
    return {_to_int(match.group("n")) for match in regex.finditer(text)}


# Catalog entries with a mana cost and with a power/toughness change.
MANA_PATTERNS = {
    "Mana payment": re.compile(r"^(?P<cost>.+)$"),
    "Cost modification": re.compile(r"\bcosts? (?P<cost>(?:\{[^}]+\})+) (?:less|more)\b", re.I),
}
MODIFIER_PATTERNS = {"Pump", "Modifies power and toughness"}

_SYMBOLS = re.compile(r"(?:\{[^}]+\})+")
_COLORED = re.compile(r"[WUBRGCSP](?:/[WUBRGCP])*")
_SIDE = r"([+\u2212\u2013-](?:\d+(?![\d\u00bd])|X))"
_MODIFIER = re.compile(rf"\bgets? {_SIDE}/{_SIDE}", re.I)


def pattern_numbers(name: str, text: str, quantity: re.Pattern[str] | None) -> Numbers:
    """Numbers that ``text`` states for the pattern ``name`` of a catalog."""
    numbers: Numbers = {}
    if quantity is not None:
        numbers[VALUE] = find_values(quantity, text)
    if name in MANA_PATTERNS:
        numbers[MANA_VALUE] = {
            value for match in MANA_PATTERNS[name].finditer(text) for value in mana_values(match["cost"])
        }
    if name in MODIFIER_PATTERNS:
        for power, toughness in _MODIFIER.findall(text):
            for measure, side in ((POWER_MODIFIER, power), (TOUGHNESS_MODIFIER, toughness)):
                if side[1:].isdigit():
                    numbers.setdefault(measure, set()).add(int(side[1:]) * (1 if side[0] == "+" else -1))
    return {measure: found for measure, found in numbers.items() if found}


def keyword_numbers(segment: str, quantity: re.Pattern[str] | None) -> Numbers:
    """Numbers of a keyword ability: ``Suspend 4—{U}`` has a value and a cost."""
    numbers: Numbers = {VALUE: find_values(quantity, segment)} if quantity is not None else {}
    # The cost ends at ":" (``Power-up — {6}{R}: Put...``) or at the end of the
    # sentence; "Equip abilities cost {2} less" states no cost of its own.
    cost = re.split(r":|\.\s", segment)[0]
    if not re.search(r"\bcosts?\b", cost, re.I):
        numbers[MANA_VALUE] = mana_values(cost)
    return {measure: found for measure, found in numbers.items() if found}


def mana_values(text: str) -> set[int]:
    """Mana value of each cost in ``text`` (none for costs with X or without mana)."""
    values = (_mana_value(run) for run in _SYMBOLS.findall(text))
    return {value for value in values if value is not None}


def _mana_value(cost: str) -> int | None:
    total = 0
    for symbol in re.findall(r"\{([^}]+)\}", cost.upper()):
        generic = symbol.split("/")[0]                # {2/W} has mana value 2
        if generic.isdigit():
            total += int(generic)
        elif _COLORED.fullmatch(symbol):
            total += 1
        else:                                         # {X}, or not mana: {T}, {E}
            return None
    return total


def add_numbers(target: dict[str, Numbers], name: str, numbers: Numbers) -> None:
    """Add the numbers of one more ability ``name`` of the card."""
    for measure, found in numbers.items():
        target.setdefault(name, {}).setdefault(measure, set()).update(found)


def card_value(numbers: set[int]) -> int:
    """The single value a card gets for a measure of an ability.

    A card is one configuration, so an ability it has twice with different
    numbers ("deals 2 damage... deals 4 damage") is described by the largest;
    for signed numbers, the one furthest from zero.
    """
    return max(numbers, key=lambda number: (abs(number), number))


def _to_int(token: str) -> int:
    word = _WORDS.get(token.casefold())
    return word if word is not None else int(token.replace(",", ""))
