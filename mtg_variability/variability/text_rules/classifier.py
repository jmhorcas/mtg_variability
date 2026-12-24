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
from mtg_variability.utils.faces import split_faces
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
# "Plainscycling {2}", "Basic landcycling {1}": variants of cycling (702.29e).
_TYPECYCLING = re.compile(r"^(?:basic )?\w+cycling\b", re.I)
# "Escape—{2}{U}, Exile five other cards": a cost without spaces around the dash.
_KEYWORD_COST = re.compile(r"^([^—.:]+\w)—(?=\S)")
# "Boast — {1}: ...": the keyword and, after it, the ability that it modifies.
_KEYWORD_PREFIX = re.compile(r"^([A-Z][\w'-]*(?: [\w'-]+)?) — (.+)$")
# What a keyword line may say after the keyword, which names no other ability.
_KEYWORD_NOTE = re.compile(r",? where X is .*$|\. (?:Activate|X can't|This cost) .*$", re.I)
_ABILITY_WORD = re.compile(r"^([A-Z][\w'’ -]{1,30}?)\s+[—–]\s+(.+)$")
_SAGA = re.compile(r"^((?:[IVX]+)(?:\s*,\s*[IVX]+)*)\s+[—–]\s+(.+)$")
_LOYALTY = re.compile(r"^\[?([+\u2212\u2013-]?\s?(?:\d+|X)|0)\]?:\s+(.+)$")
# Lines that continue the ability above: the modes of a modal ability (rule 700.2),
# written after "•", a pawprint cost or an additional cost ("+ {2} — ..."), and the
# rows of the results table of a die roll (706.3), "10—19 | ...".
_MODE = re.compile(r"^(?:[•*]|(?:\{P\})+\s+[—–]|\+\s*(?:\{[^}]+\})+\s+[—–])\s*")
_RESULT = re.compile(r"^\d+(?:\s*[—–-]\s*\d+|\+)?\s*\|\s*")
_ROLL = re.compile(r"\brolls?\b", re.I)
_MODE_NAME = re.compile(r"^[A-Z][^.—–]{0,40}\s+[—–]\s+")
# "8+ | Flying": the ability that a station card has from that number of counters.
_STATION = re.compile(r"^\d+\+\s*\|\s*")
# The new power and toughness are part of the level symbol above (711.2), not an ability.
_LEVEL_SIZE = re.compile(r"^\[?[\d*]+/[\d*]+\]?$")
_COLORS = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green"}
_SYMBOL = re.compile(r"\{([^}]*)\}")        # {G}, or {G/W} and {G/P}, which have several parts
_REMINDER = re.compile(r"\([^)]*\)")
_TRIGGER_START = re.compile(r"^(when|whenever|at)\b", re.I)
_REPLACEMENT_LINE = re.compile(
    r"\binstead\b|\bskip\b|^as .*\benters?\b|enters? (the battlefield )?(tapped|with)\b"
    r"|enters? (the battlefield )?as a copy|\bprevent\b.*\bwould\b|\bwould\b.*\bprevent\b",
    re.I,
)
# Instructions about activating the ability, which are not part of its effect
# (rule 602.1b): when, how often or by whom, and what it costs.
_ACTIVATION_INSTRUCTION = re.compile(
    r"(?:^|(?<=[.\"]))\s*(?:activate (?:this ability |each [^.]*ability )?(?:only|no more than)\b"
    r"|(?:any|only) [^.]*\bmay activate this ability\b|this ability costs? )[^.]*(?:\.|$)",
    re.I,
)
# Lines of an instant or sorcery that are static abilities, not instructions to
# follow when it resolves (rules 113.3a, 601.2, 604.1): how to cast it and its cost.
_SPELL_STATIC = re.compile(
    r"^(?:as an additional cost to cast (?:this spell|~)|cast (?:this spell|~) only"
    r"|(?:this spell|~) (?:costs?|can't be countered)\b"
    r"|~ is (?:colorless|all colors)\b"             # characteristic-defining, also in a spell (604.3)
    r"|(?:[^.]*, )?you may (?:cast (?:this spell|~)|[^.]* rather than pay (?:this spell|~)'s mana cost))",
    re.I,
)
_NOT_KEYWORD_REMAINDER = re.compile(
    r"\b(you|your|target|creatures?|each|all|other|gets?|have|has|can|deals?|"
    r"player|opponents?|when|whenever|at|if|that|this|it)\b",
    re.I,
)
_PARAM_KEYWORDS = {"protection", "enchant", "ward", "landwalk", "equip", "bands with other", "hexproof", "affinity", "partner", "offering", "champion", "craft"}
_COST_HINT = re.compile(r"\{|\b(sacrifice|discard|pay|exile|remove|return|tap|untap|put|reveal|mill|exert)\b", re.I)
_COST_NOT = re.compile(r"^(choose|when|whenever|at|if|you|target|each|all)\b", re.I)


@dataclass
class _Open:
    """The last ability read, that modes and die results may continue."""

    ability: AbilityProfile
    group: str                 # its group of effects
    rolls: bool = False        # it rolls dice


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
    mana_colors: set[str] = field(default_factory=set)
    """Colors of the mana symbols of the text (903.4), without the reminder text (903.4c)."""

    @property
    def ability_total(self) -> int:
        """Abilities of the card: keywords plus the abilities of the other categories."""
        return len(self.keywords) + sum(p.count for p in self.categories.values())

    @property
    def pattern_total(self) -> int:
        """Keywords plus every condition, cost and effect recognised in the abilities."""
        return len(self.keywords) + sum(len(g) for p in self.categories.values() for g in p.groups.values())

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
        # "Cast or play" covers the actions "Cast" and "Play": one effect, one variant.
        known = {part for name, _ in P.EFFECTS for part in (name.casefold(), *name.casefold().split(" or "))}
        entries = [
            (name, P.ACTIONS.get(name) or re.compile(rf"\b{re.escape(name.casefold())}(s|es|ed)?\b", re.I))
            for name in actions
            if name.casefold() not in known and " " not in name.strip()
        ]
        return tuple(entries)

    # -- public ------------------------------------------------------------

    def classify(self, text: str, card_name: str = "", type_line: str = "") -> TextProfile:
        """Describe the text of a card; ``type_line`` has the type of every face."""
        profile = TextProfile()
        for symbol in _SYMBOL.findall(_REMINDER.sub("", text or "")):
            profile.mana_colors.update(_COLORS[part] for part in symbol.split("/") if part in _COLORS)

        for face_text, face_type in split_faces(self._norm((text or "").replace("\\n", "\n")), type_line):
            is_spell = bool(re.search(r"\b(instant|sorcery)\b", face_type, re.I))
            open_ability: _Open | None = None
            for line in self._lines(face_text, card_name):
                open_ability = self._classify_line(line, is_spell, profile, open_ability)

        return profile

    # -- text preparation --------------------------------------------------

    @staticmethod
    def _lines(text: str, card_name: str) -> list[str]:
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
            if line and not _LEVEL_SIZE.match(line):
                lines.append(line)
        return lines

    # -- per line ----------------------------------------------------------

    def _classify_line(
        self, line: str, is_spell: bool, profile: TextProfile, previous: _Open | None = None
    ) -> _Open | None:
        """Add a line to the profile; return its ability if the next lines may continue it."""
        mode = _MODE.match(line) or (_RESULT.match(line) if previous is not None and previous.rolls else None)
        if mode:
            text = line[mode.end():]
            if previous is None and is_spell:         # the modes come after a keyword (Spree)
                previous = self._spell(profile)
            if previous is not None:
                previous.ability.add(previous.group, self._effects(text))
                return previous
            # After "As ~ enters, choose Khans or Dragons", each item is an ability.
            self._classify_line(_MODE_NAME.sub("", text), is_spell, profile)
            return None                               # the next item does not continue it

        line = _STATION.sub("", line)
        prefix = _KEYWORD_PREFIX.match(line)
        introduced = self._keywords.get(prefix.group(1).casefold()) if prefix else None
        keywords = self._keyword_line(line) if introduced is None else {}
        if keywords:
            profile.add_keywords(keywords)
            return None

        if introduced is not None:
            profile.add_keywords({introduced: keyword_numbers(line, self._quantities.get(introduced))})
            line = prefix.group(2)

        saga = _SAGA.match(line)
        if saga:
            return self._triggered({"Saga chapter": {}}, saga.group(2), profile)

        word = _ABILITY_WORD.match(line)
        if word and word.group(1).casefold() not in self._keywords and not word.group(1).startswith("Choose"):
            profile.ability_words.add(word.group(1).strip())
            line = word.group(2).strip()
            keywords = self._keyword_line(line)
            if keywords:
                profile.add_keywords(keywords)
                return None

        loyalty = _LOYALTY.match(line)
        if loyalty:
            return self._activated({"Loyalty cost": {}}, loyalty.group(2), profile)

        if _TRIGGER_START.match(line):
            condition, _, effect = line.partition(", ")
            return self._triggered(
                self._match(P.TRIGGER_CONDITIONS, condition, P.OTHER_TRIGGER), effect or condition, profile
            )

        cost, effect = self._activation(line)
        if cost is not None:
            return self._activated(self._costs(cost), effect, profile)

        if is_spell and not _SPELL_STATIC.match(line):
            spell = self._spell(profile, line)
            spell.ability.add(spell.group, self._effects(line))
            return spell

        if _REPLACEMENT_LINE.search(line):
            ability = profile.profile(REPLACEMENT)
            ability.count += 1
            ability.add(
                "replacement_pattern", self._match(P.REPLACEMENT_PATTERNS, line, P.OTHER_REPLACEMENT)
            )
            return None

        ability = profile.profile(STATIC)
        ability.count += 1
        ability.add("static_pattern", self._match(P.STATIC_PATTERNS, line, P.OTHER_STATIC))
        return None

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

    @staticmethod
    def _spell(profile: TextProfile, line: str = "") -> _Open:
        ability = profile.profile(SPELL)
        ability.count += 1
        return _Open(ability, "spell_effect", bool(_ROLL.search(line)))

    def _triggered(self, conditions: Matches, effect: str, profile: TextProfile) -> _Open:
        ability = profile.profile(TRIGGERED)
        ability.count += 1
        ability.add("trigger_condition", conditions)
        ability.add("triggered_effect", self._effects(effect))
        return _Open(ability, "triggered_effect", bool(_ROLL.search(effect)))

    def _activated(self, costs: Matches, effect: str, profile: TextProfile) -> _Open:
        ability = profile.profile(ACTIVATED)
        ability.count += 1
        ability.add("activation_cost", costs)
        ability.add("activated_effect", self._effects(_ACTIVATION_INSTRUCTION.sub("", effect).strip()))
        return _Open(ability, "activated_effect", bool(_ROLL.search(effect)))

    @staticmethod
    def _activation(line: str) -> tuple[str | None, str]:
        cost, sep, effect = line.partition(": ")
        if not sep or len(cost) > 120 or '"' in cost or _COST_NOT.match(cost) or not _COST_HINT.search(cost):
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
        line = _KEYWORD_NOTE.sub("", line)
        with_cost = _KEYWORD_COST.match(line)
        if with_cost:                      # the commas after the dash belong to the cost
            *names, last = re.split(r"[,;]\s*", with_cost.group(1))
            segments = [*names, last + line[with_cost.end(1):]]
        elif re.match(r"enchant\b[^.]*$", line, re.I):          # "Enchant artifact, creature, or land"
            segments = [line]
        else:
            segments = re.split(r"[,;](?!\s*(?:and )?from\b)\s*", line)       # "protection from X, from Y"
        for segment in segments:
            segment = segment.strip().rstrip(".")
            if not segment:
                continue
            name = self._keyword_segment(segment.partition("—")[0] if with_cost else segment)
            if name is None:
                return {}
            found.setdefault(name, {})
            add_numbers(found, name, keyword_numbers(segment, self._quantities.get(name)))
        return found

    def _keyword_segment(self, segment: str) -> str | None:
        lowered = segment.casefold()

        if _LANDWALK.match(segment):
            return self._keywords.get("landwalk")
        if _TYPECYCLING.match(segment):
            return self._keywords.get("cycling")

        for key in self._ordered:
            if lowered == key or (lowered.startswith(key) and not lowered[len(key)].isalpha()):
                remainder = segment[len(key):]
                if key in _PARAM_KEYWORDS or (
                    len(remainder) <= 45 and not _NOT_KEYWORD_REMAINDER.search(remainder)
                ):
                    return self._keywords[key]
        return None
