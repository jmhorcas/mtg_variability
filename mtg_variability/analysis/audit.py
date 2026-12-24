"""Audit: which mechanics, types and wording does the pipeline NOT understand?

The vocabulary used by Phases 2-3 comes from the Comprehensive Rules version
set in config.toml (keywords 701/702, taxonomy of types) and from the pattern
catalogs of the text classifier. Whatever is newer, or simply not covered, would
be dropped or lumped under "Other ..." without any warning. This module makes it
visible, using the downloaded cards:

* **keywords**: Scryfall's ``keywords`` column against the classifier's known
  keyword abilities/actions;
* **type words**: card types, supertypes and subtypes of the type line that the
  taxonomy does not know;
* **text patterns by year**: share of ability lines that fall into an
  "Other ..." bucket (a rising curve means new wording is not being captured).
"""

from __future__ import annotations

import ast
import csv
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mtg_variability.config import PipelineConfig
from mtg_variability.rules.source import ensure_taxonomy, load_rules
from mtg_variability.utils.faces import full_type_line
from mtg_variability.utils.progress import tracked
from mtg_variability.variability.extractors.type_system import TypeLineParser
from mtg_variability.variability.taxonomy.loader import load_taxonomy
from mtg_variability.variability.text_rules import TextRuleClassifier

logger = logging.getLogger(__name__)

csv.field_size_limit(10**9)
_ABILITY_WORD_LINE = re.compile(r"(?m)^\s*([A-Z][\w'’ -]{1,30}?)\s+[—–]\s+\S")


@dataclass
class Sighting:
    """Where and how often something was seen."""

    count: int = 0
    first_order: int = 0
    first_code: str = ""
    first_date: str = ""
    examples: list[str] = field(default_factory=list)

    def add(self, order: int, code: str, date: str, example: str) -> None:
        if self.count == 0:
            self.first_order, self.first_code, self.first_date = order, code, date
        self.count += 1
        if len(self.examples) < 3 and example not in self.examples:
            self.examples.append(example)


@dataclass
class YearStats:
    cards: int = 0
    ability_lines: int = 0
    other_lines: int = 0


@dataclass
class AuditResult:
    keywords: dict[str, Sighting] = field(default_factory=lambda: defaultdict(Sighting))
    type_words: dict[tuple[str, str], Sighting] = field(default_factory=lambda: defaultdict(Sighting))
    by_year: dict[str, YearStats] = field(default_factory=lambda: defaultdict(YearStats))
    cards: int = 0
    rules_date: str = ""
    keywords_column: bool = False


def _as_list(text: str) -> list[str]:
    if not text or not text.strip():
        return []
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return [text.strip()]
    return [str(v) for v in value] if isinstance(value, (list, tuple)) else [str(value)]


def audit_cards(
    expansions: Iterable[tuple[int, str, str, Path]],
    classifier: TextRuleClassifier,
    parser: TypeLineParser,
    rules_date: str = "",
) -> AuditResult:
    """``expansions``: (order, code, release_date, csv path) in Phase 1 order."""
    result = AuditResult(rules_date=rules_date)

    for order, code, date, path in expansions:
        year = date[:4] or "unknown"
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                name = row.get("name", "")
                result.cards += 1
                stats = result.by_year[year]
                stats.cards += 1

                if "keywords" in row:
                    result.keywords_column = True
                    text = row.get("text", "")
                    for keyword in _as_list(row["keywords"]):
                        if not classifier.knows_keyword(keyword):
                            result.keywords[keyword].add(order, code, date, name)

                parsed = parser.parse(row.get("type", ""))
                for word in parsed.unknown_prefix_values:
                    result.type_words[("card type / supertype", word)].add(order, code, date, name)
                for word in parsed.unknown_subtypes:
                    result.type_words[("subtype", word)].add(order, code, date, name)

                profile = classifier.classify(row.get("text", ""), name, full_type_line(row))
                for ability in profile.categories.values():
                    stats.ability_lines += ability.count
                    if any(v.startswith("Other") for vs in ability.groups.values() for v in vs):
                        stats.other_lines += ability.count
    return result


def ability_word_hint(keyword: str, sample_text: str) -> bool:
    """A keyword written as ``Word — ...`` in the text is an ability word."""
    return any(m.group(1).casefold() == keyword.casefold() for m in _ABILITY_WORD_LINE.finditer(sample_text))


def write_reports(result: AuditResult, folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    cutoff = result.rules_date

    def sightings(path: Path, header: list[str], rows: list[list[Any]]) -> Path:
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    after = lambda s: "yes" if cutoff and s.first_date and s.first_date > cutoff else ""  # noqa: E731
    files = {
        "keywords": sightings(
            folder / "audit_keywords_unknown.csv",
            ["keyword", "cards", "first_expansion_order", "first_expansion_code", "first_release_date",
             "first_seen_after_rules_version", "example_cards"],
            [[k, s.count, s.first_order, s.first_code, s.first_date, after(s), "; ".join(s.examples)]
             for k, s in sorted(result.keywords.items(), key=lambda kv: -kv[1].count)],
        ),
        "type_words": sightings(
            folder / "audit_type_words_unknown.csv",
            ["kind", "word", "cards", "first_expansion_order", "first_expansion_code", "first_release_date",
             "first_seen_after_rules_version", "example_cards"],
            [[kind, w, s.count, s.first_order, s.first_code, s.first_date, after(s), "; ".join(s.examples)]
             for (kind, w), s in sorted(result.type_words.items(), key=lambda kv: -kv[1].count)],
        ),
        "text_by_year": sightings(
            folder / "audit_text_other_by_year.csv",
            ["year", "cards", "ability_lines", "lines_in_other_buckets", "other_pct"],
            [[y, s.cards, s.ability_lines, s.other_lines,
              round(100 * s.other_lines / s.ability_lines, 2) if s.ability_lines else 0]
             for y, s in sorted(result.by_year.items())],
        ),
    }
    return files


def run_audit(
    config: PipelineConfig, limit: int | None = None, log: Callable[[str], None] = logger.info
) -> tuple[AuditResult, dict[str, Path]]:
    taxonomy = load_taxonomy(ensure_taxonomy(config))
    rules = load_rules(config)
    classifier = TextRuleClassifier.from_rules(rules)
    parser = TypeLineParser(taxonomy)

    dates = {}
    if config.expansions_file.is_file():
        with config.expansions_file.open(encoding="utf-8-sig", newline="") as handle:
            dates = {r["code"]: r.get("release_date", "") for r in csv.DictReader(handle)}

    expansions = []
    for path in sorted(config.products_dir.glob("*.csv")):
        order, rest = path.stem.split("-", 1)
        code = rest.split("-", 1)[0]
        expansions.append((int(order), code, dates.get(code, ""), path))
    if limit:
        expansions = expansions[:limit]

    result = audit_cards(tracked(expansions, "sets audited", log), classifier, parser, getattr(taxonomy, "rules_effective_date", "") or "")
    return result, write_reports(result, config.reports_dir)
