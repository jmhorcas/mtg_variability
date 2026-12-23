"""Rules-text classifier.

Splits the oracle text of a card into abilities (Comprehensive Rules 113.3)
and describes each one with the *patterns* it matches: trigger condition,
activation cost, effects, static pattern... The classifier is pure and
deterministic so Phase 2 (extraction) and Phase 3 (coverage validation) can
share it.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from mtg_variability.rules import ComprehensiveRules
from mtg_variability.variability.text_rules import patterns as P
from mtg_variability.variability.text_rules.quantities import (
    QUANTITIES,
    Numbers,
    add_numbers,
    keyword_numbers,
    keyword_quantity,
    pattern_numbers,
)

# Ability categories (rule 113.3) ------------------------------------------------
TRIGGERED = "triggered_abilities"
ACTIVATED = "activated_abilities"
STATIC = "static_abilities"
REPLACEMENT = "replacement_effects"
SPELL = "spell_abilities"
CATEGORIES = (TRIGGERED, ACTIVATED, STATIC, REPLACEMENT, SPELL)

# Pattern groups per category ----------------------------------------------------
GROUPS = {
    TRIGGERED: ("trigger_condition", "triggered_effect"),
    ACTIVATED: ("activation_cost", "activated_effect"),
    STATIC: ("static_pattern",),
    REPLACEMENT: ("replacement_pattern",),
    SPELL: ("spell_effect",),
}

_LANDWALK = re.compile(r"^(plains|island|swamp|mountain|forest|snow|desert|legendary|nonbasic)\s?walk\b", re.I)
_ABILITY_WORD = re.compile(r"^([A-Z][\w'’ -]{1,30}?)\s+[—–]\s+(.+)$")
_SAGA = re.compile(r"^((?:[IVX]+)(?:\s*,\s*[IVX]+)*)\s+[—–]\s+(.+)$")
_LOYALTY = re.compile(r"^\[?([+\u2212\u2013-]?\s?(?:\d+|X)|0)\]?:\s+(.+)$")
_REMINDER = re.compile(r"\([^)]*\)")
_TRIGGER_START = re.compile(r"^(when|whenever|at)\b", re.I)
_REPLACEMENT_LINE = re.compile(
    r"\binstead\b|\bskip\b|^as .*\benters?\b|enters? (the battlefield )?(tapped|with)\b"
    r"|enters? (the battlefield )?as a copy|\bprevent\b.*\bwould\b",
    re.I,
)
_NOT_KEYWORD_REMAINDER = re.compile(
    r"\b(you|your|target|creatures?|each|all|other|gets?|have|has|can|deals?|"
    r"player|opponents?|when|whenever|at|if|that|this|it)\b",
    re.I,
)
_PARAM_KEYWORDS = {"protection", "enchant", "ward", "landwalk", "equip", "bands with other", "hexproof", "affinity", "partner", "offering", "champion"}
_COST_HINT = re.compile(r"\{|\b(sacrifice|discard|pay|exile|remove|return|tap|untap|put|reveal|mill|exert)\b", re.I)
_COST_NOT = re.compile(r"^(choose|when|whenever|at|if|you|target|each|all)\b", re.I)


# Matched patterns, each with the fixed numbers it states (see ``quantities``).
Matches = dict[str, Numbers]


@dataclass
class AbilityProfile:
    """Aggregated description of the abilities of one category in a card."""

    count: int = 0
    groups: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # group -> pattern -> numbers stated by the abilities of the card
    values: dict[str, dict[str, Numbers]] = field(default_factory=lambda: defaultdict(dict))

    def add(self, group: str, matches: Matches) -> None:
        self.groups[group].update(matches)
        for name, numbers in matches.items():
            add_numbers(self.values[group], name, numbers)


@dataclass
class TextProfile:
    """Everything the classifier knows about the text of one card."""

    keywords: set[str] = field(default_factory=set)
    keyword_values: dict[str, Numbers] = field(default_factory=dict)
    ability_words: set[str] = field(default_factory=set)
    categories: dict[str, AbilityProfile] = field(default_factory=dict)

    def add_keywords(self, matches: Matches) -> None:
        self.keywords.update(matches)
        for name, numbers in matches.items():
            add_numbers(self.keyword_values, name, numbers)

    def profile(self, category: str) -> AbilityProfile:
        return self.categories.setdefault(category, AbilityProfile())


_ALIASES = {
    "megamorph": "Morph", "disguise": "Morph", "transmute": "Transmute",
    "level up": "Level Up", "soulbond": "Soulbond", "partner with": "Partner",
}

# Kept for readers of the module: AbilityGroup documents one pattern group.
AbilityGroup = tuple[str, str]


class TextRuleClassifier:
    """Classify the rules text of a card using the pattern catalogs."""

    def __init__(
        self,
        keyword_abilities: Iterable[str],
        keyword_actions: Iterable[str] = (),
        numeric_keywords: Iterable[str] = (),
    ) -> None:
        keyword_actions = tuple(keyword_actions)
        self._quantities = QUANTITIES | {
            name: keyword_quantity(name) for name in map(self._norm, numeric_keywords)
        }
        canonical = [self._norm(k).strip() for k in keyword_abilities if k.strip()]
        self._keywords: dict[str, str] = {}
        for name in canonical:
            self._keywords[name.casefold()] = name
            # "Daybound and Nightbound" is written as two separate keywords.
            for part in name.split(" and "):
                self._keywords.setdefault(part.strip().casefold(), name)
        for alias, target in _ALIASES.items():
            if target.casefold() in self._keywords:
                self._keywords.setdefault(alias, self._keywords[target.casefold()])
        self._ordered = sorted(self._keywords, key=len, reverse=True)
        self._actions = self._action_catalog(keyword_actions)
        self._action_names = {self._norm(a).strip().casefold() for a in keyword_actions}

    @classmethod
    def from_rules(cls, rules: ComprehensiveRules) -> TextRuleClassifier:
        """Classifier with the vocabulary of a Comprehensive Rules version."""
        return cls(rules.keyword_abilities(), rules.keyword_actions(), rules.numeric_keywords())

    def knows_keyword(self, name: str) -> bool:
        """True if ``name`` is a keyword ability/action the classifier recognises."""
        key = self._norm(name).strip().casefold()
        return key in self._keywords or key in self._action_names

    @staticmethod
    def _norm(text: str) -> str:
        return text.replace("’", "'").replace("‘", "'")

    @staticmethod
    def _action_catalog(actions: Iterable[str]) -> P.Catalog:
        """Keyword actions (rule 701) not already covered by EFFECTS."""
        known = {name.casefold() for name, _ in P.EFFECTS}
        entries = [
            (name, re.compile(rf"\b{re.escape(name.casefold())}(s|es|ed)?\b", re.I))
            for name in actions
            if name.casefold() not in known and " " not in name.strip()
        ]
        return tuple(entries)

    # -- public ------------------------------------------------------------

    def classify(self, text: str, card_name: str = "", type_line: str = "") -> TextProfile:
        profile = TextProfile()
        is_spell = bool(re.search(r"\b(instant|sorcery)\b", type_line, re.I))

        for line in self._lines(text, card_name):
            self._classify_line(line, is_spell, profile)

        return profile

    # -- text preparation --------------------------------------------------

    @staticmethod
    def _lines(text: str, card_name: str) -> list[str]:
        text = TextRuleClassifier._norm((text or "").replace("\\n", "\n"))
        text = _REMINDER.sub("", text)

        # Longest name first and in a fixed order: replacing the short form
        # ("Karrthus") before the full name ("Karrthus, Tyrant of Jund")
        # would leave ", Tyrant of Jund" behind and break the trigger split.
        # Multi-face cards are named "Front // Back": every face name is replaced.
        candidates = {card_name}
        for face in card_name.split(" // "):
            candidates.update({face.strip(), face.strip().split(",")[0]})
        names = sorted(candidates - {""}, key=lambda n: (-len(n), n))
        for name in names:
            text = text.replace(name, "~")

        lines = []
        for raw in text.split("\n"):
            line = raw.strip()
            if line and not line.startswith(("•", "*")):
                lines.append(line)
        return lines

    # -- per line ----------------------------------------------------------

    def _classify_line(self, line: str, is_spell: bool, profile: TextProfile) -> None:
        keywords = self._keyword_line(line)
        if keywords:
            profile.add_keywords(keywords)
            return

        saga = _SAGA.match(line)
        if saga:
            self._triggered({"Saga chapter": {}}, saga.group(2), profile)
            return

        word = _ABILITY_WORD.match(line)
        if word and word.group(1).casefold() not in self._keywords and not word.group(1).startswith("Choose"):
            profile.ability_words.add(word.group(1).strip())
            line = word.group(2).strip()
            keywords = self._keyword_line(line)
            if keywords:
                profile.add_keywords(keywords)
                return

        loyalty = _LOYALTY.match(line)
        if loyalty:
            self._activated({"Loyalty cost": {}}, loyalty.group(2), profile)
            return

        if _TRIGGER_START.match(line):
            condition, _, effect = line.partition(", ")
            self._triggered(self._match(P.TRIGGER_CONDITIONS, condition, P.OTHER_TRIGGER), effect or condition, profile)
            return

        cost, effect = self._activation(line)
        if cost is not None:
            self._activated(self._costs(cost), effect, profile)
            return

        if is_spell:
            ability = profile.profile(SPELL)
            ability.count += 1
            ability.add("spell_effect", self._effects(line))
            return

        if _REPLACEMENT_LINE.search(line):
            ability = profile.profile(REPLACEMENT)
            ability.count += 1
            ability.add(
                "replacement_pattern", self._match(P.REPLACEMENT_PATTERNS, line, P.OTHER_REPLACEMENT)
            )
            return

        ability = profile.profile(STATIC)
        ability.count += 1
        ability.add("static_pattern", self._match(P.STATIC_PATTERNS, line, P.OTHER_STATIC))

    # -- helpers -----------------------------------------------------------

    def _effects(self, text: str) -> Matches:
        return self._match(P.EFFECTS + self._actions, text, P.OTHER_EFFECT)

    def _match(self, catalog: P.Catalog, text: str, fallback: str) -> Matches:
        """Patterns of ``catalog`` found in ``text`` with their numbers."""
        found = {
            name: pattern_numbers(name, text, self._quantities.get(name))
            for name, rx in catalog if rx.search(text)
        }
        return found or {fallback: {}}

    def _triggered(self, conditions: Matches, effect: str, profile: TextProfile) -> None:
        ability = profile.profile(TRIGGERED)
        ability.count += 1
        ability.add("trigger_condition", conditions)
        ability.add("triggered_effect", self._effects(effect))

    def _activated(self, costs: Matches, effect: str, profile: TextProfile) -> None:
        ability = profile.profile(ACTIVATED)
        ability.count += 1
        ability.add("activation_cost", costs)
        ability.add("activated_effect", self._effects(effect))

    @staticmethod
    def _activation(line: str) -> tuple[str | None, str]:
        cost, sep, effect = line.partition(": ")
        if not sep or len(cost) > 120 or _COST_NOT.match(cost) or not _COST_HINT.search(cost):
            return None, line
        return cost, effect

    def _costs(self, cost: str) -> Matches:
        found: Matches = {}
        for part in re.split(r",\s*(?![^{]*\})", cost):
            for name, numbers in self._match(P.ACTIVATION_COSTS, part.strip(), P.OTHER_COST).items():
                found.setdefault(name, {})
                add_numbers(found, name, numbers)
        return found

    def _keyword_line(self, line: str) -> Matches:
        """Return keyword names (with their numbers) if the whole line is a list of keywords."""
        found: Matches = {}
        for segment in re.split(r"[,;]\s*", line):
            segment = segment.strip().rstrip(".")
            if not segment:
                continue
            name = self._keyword_segment(segment)
            if name is None:
                return {}
            found.setdefault(name, {})
            add_numbers(found, name, keyword_numbers(segment, self._quantities.get(name)))
        return found

    def _keyword_segment(self, segment: str) -> str | None:
        lowered = segment.casefold()

        if _LANDWALK.match(segment):
            return self._keywords.get("landwalk")

        for key in self._ordered:
            if lowered == key or (lowered.startswith(key) and not lowered[len(key)].isalpha()):
                remainder = segment[len(key):]
                if key in _PARAM_KEYWORDS or (
                    len(remainder) <= 45 and not _NOT_KEYWORD_REMAINDER.search(remainder)
                ):
                    return self._keywords[key]
        return None
