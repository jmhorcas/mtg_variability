"""Parser and index of the Comprehensive Rules text file.

Used to attach the *official wording* of a rule to feature-model features
(``doc`` attribute) and to discover keyword abilities / keyword actions
(rules 701 and 702) instead of hard-coding them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_RULE_LINE = re.compile(r"^(\d{3}(?:\.\d+[a-z]*)?)\.? (.+)$")
_TOP_LEVEL = re.compile(r"^\d{3}$")
_SECOND_LEVEL = re.compile(r"^\d{3}\.\d+$")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(])")


@dataclass(frozen=True)
class Rule:
    """One numbered rule."""

    number: str
    text: str

    @property
    def is_heading(self) -> bool:
        """Headings are short titles without a final period."""
        return len(self.text) < 70 and not self.text.endswith((".", ":", "”"))


class ComprehensiveRules:
    """Index of rules by number, with excerpt and keyword lookup."""

    def __init__(self, rules: list[Rule]) -> None:
        self._order = [rule.number for rule in rules]
        self._rules = {rule.number: rule for rule in rules}
        self._headings: dict[str, str] = {}
        for rule in rules:
            if rule.is_heading and (
                _SECOND_LEVEL.match(rule.number) or _TOP_LEVEL.match(rule.number)
            ):
                self._headings.setdefault(rule.text.casefold(), rule.number)

    @classmethod
    def from_file(cls, path: Path) -> ComprehensiveRules:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        lines = text.replace("\r\n", "\n").split("\n")

        # The table of contents repeats the headings: start at the body.
        starts = [i for i, line in enumerate(lines) if line.startswith("100. General")]
        body = lines[starts[-1]:] if starts else lines
        end = next(
            (i for i, line in enumerate(body) if line.strip() == "Glossary" and i > 100),
            len(body),
        )

        rules: list[Rule] = []
        for line in body[:end]:
            match = _RULE_LINE.match(line.strip())
            if match:
                rules.append(Rule(match.group(1), match.group(2).strip()))

        if not rules:
            raise ValueError(f"No rules found in {path}.")

        return cls(rules)

    def get(self, number: str) -> Rule | None:
        return self._rules.get(number)

    def __contains__(self, number: str) -> bool:
        return number in self._rules

    def heading_number(self, title: str) -> str | None:
        """Rule number of a section titled ``title`` (e.g. ``Deathtouch``)."""
        return self._headings.get(title.strip().casefold())

    def keyword_number(self, name: str) -> str | None:
        """Rule number of a keyword ability (702.x) or action (701.x)."""
        number = self.heading_number(name)
        return number if number and number[:3] in {"701", "702"} else None

    def keywords(self) -> dict[str, str]:
        """Keyword abilities (702) and keyword actions (701): name -> number."""
        return {
            self._rules[number].text: number
            for number in self._order
            if _SECOND_LEVEL.match(number)
            and number[:3] in {"701", "702"}
            and self._rules[number].is_heading
        }

    def keyword_abilities(self) -> list[str]:
        """Names of the keyword abilities (rule 702)."""
        return [n for n, number in self.keywords().items() if number.startswith("702")]

    def keyword_actions(self) -> list[str]:
        """Names of the keyword actions (rule 701)."""
        return [n for n, number in self.keywords().items() if number.startswith("701")]

    def numeric_keywords(self) -> list[str]:
        """Keywords defined with a numeric parameter (``Scry N``, ``Toxic N``)."""
        found = []
        for name, number in self.keywords().items():
            parameter = re.compile(rf"\b{re.escape(name)}(?:s|es)? (?:\[[^\]]+\] )?N\b", re.I)
            if any(
                parameter.search(self._rules[child].text)
                for child in self._order
                if child.startswith(number) and child[len(number):].isalpha()
            ):
                found.append(name)
        return found

    def excerpt(self, number: str, max_chars: int = 400) -> str | None:
        """Official wording of a rule, cut at a sentence boundary.

        Headings (e.g. ``205. Type Line``) resolve to their first sub-rule.
        """
        rule = self._rules.get(number)

        if rule is None:
            return None

        if rule.is_heading:
            child = self._first_child(number)
            if child is not None:
                rule = child

        text = rule.text

        # Lead-in rules ("There are four categories of abilities:") only make
        # sense together with the lettered sub-rules that enumerate them.
        if text.endswith(":"):
            for number_ in self._order:
                tail = number_[len(rule.number):]
                if number_.startswith(rule.number) and tail[:1].isalpha() and len(tail) == 1:
                    text = f"{text} {self._rules[number_].text}"
                    if len(text) > max_chars:
                        break

        return self._truncate(text, max_chars)

    def _first_child(self, number: str) -> Rule | None:
        for candidate in self._order:
            if candidate == number or not candidate.startswith(number):
                continue
            tail = candidate[len(number):]
            # 205 -> 205.1 ; 702.2 -> 702.2a (never 702.20)
            if tail.startswith(".") or tail[0].isalpha():
                return self._rules[candidate]
        return None

    @staticmethod
    def _truncate(text: str, max_chars: int) -> str:
        if len(text) <= max_chars:
            return text

        cut = 0
        for match in _SENTENCE_END.finditer(text):
            if match.start() > max_chars:
                break
            cut = match.start()

        if cut:
            return text[:cut].rstrip()

        return text[: max_chars - 1].rstrip() + "…"
