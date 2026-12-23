"""The audit reports vocabulary the pipeline does not know."""

import csv

from mtg_variability.analysis.audit import audit_cards, write_reports
from mtg_variability.rules import ComprehensiveRules
from mtg_variability.variability.extractors.type_system import TypeLineParser
from mtg_variability.variability.taxonomy.loader import load_taxonomy
from mtg_variability.variability.text_rules import TextRuleClassifier


def write_cards(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["name", "type", "text", "keywords"])
        writer.writeheader()
        writer.writerows(rows)
    return path


def tools(rules_file, taxonomy_file):
    rules = ComprehensiveRules.from_file(rules_file)
    taxonomy = load_taxonomy(taxonomy_file)
    return TextRuleClassifier(rules.keyword_abilities(), rules.keyword_actions()), TypeLineParser(taxonomy)


def test_unknown_keyword_type_word_and_other_buckets_are_reported(tmp_path, rules_file, taxonomy_file):
    old = write_cards(tmp_path / "old.csv", [
        {"name": "Bear", "type": "Creature — Bear", "text": "Flying", "keywords": "['Flying']"},
    ])
    new = write_cards(tmp_path / "new.csv", [
        {"name": "Zorb", "type": "Creature — Zorbling", "text": "Frobnicate 2\nWhenever a gizmo does something odd, do a thing.",
         "keywords": "['Frobnicate', 'Flying']"},
        {"name": "Zorb Two", "type": "Creature — Zorbling", "text": "Frobnicate 1", "keywords": "['Frobnicate']"},
    ])
    classifier, parser = tools(rules_file, taxonomy_file)

    result = audit_cards([(1, "OLD", "1993-08-05", old), (2, "NEW", "2027-01-15", new)], classifier, parser, "2026-11-06")
    files = write_reports(result, tmp_path / "reports")

    assert set(result.keywords) == {"Frobnicate"}                      # Flying is known
    frob = result.keywords["Frobnicate"]
    assert (frob.count, frob.first_code, frob.first_date) == (2, "NEW", "2027-01-15")
    assert result.type_words[("subtype", "Zorbling")].count == 2
    assert result.by_year["2027"].ability_lines >= 1 and result.by_year["1993"].other_lines == 0

    rows = list(csv.DictReader(files["keywords"].open(encoding="utf-8")))
    assert rows[0]["keyword"] == "Frobnicate" and rows[0]["first_seen_after_rules_version"] == "yes"


def test_known_vocabulary_is_not_reported(tmp_path, rules_file, taxonomy_file):
    cards = write_cards(tmp_path / "a.csv", [
        {"name": "Angel", "type": "Creature — Angel", "text": "Flying, vigilance", "keywords": "['Flying', 'Vigilance']"},
        {"name": "Scry card", "type": "Instant", "text": "Scry 2.", "keywords": "['Scry']"},     # keyword action
    ])
    classifier, parser = tools(rules_file, taxonomy_file)

    result = audit_cards([(1, "A", "2020-01-01", cards)], classifier, parser)

    assert not result.keywords and not result.type_words
