"""Tests for Comprehensive Rules excerpts as feature docs."""

import pytest
from fm_helpers import categorical, numeric, spec

from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.documentation import RuleDocumenter
from mtg_variability.rules import ComprehensiveRules

CR = """Contents
100. General
Glossary
100. General
202. Mana Cost and Color
202.3. The mana value of an object is the total amount of mana in its mana cost, regardless of color. Example: it's {3}{U}{U}.
205. Type Line
205.1. The type line is printed directly below the illustration.
702. Keyword Abilities
702.2. Deathtouch
702.2a Deathtouch is a static ability.
Glossary
"""


@pytest.fixture
def rules(tmp_path):
    path = tmp_path / "cr.txt"
    path.write_text(CR, encoding="utf-8")
    return ComprehensiveRules.from_file(path)


def attrs(feature):
    return {a.name: a.default_value for a in feature.get_attributes()}


def test_excerpt_of_a_rule_and_of_a_heading(rules):
    assert rules.excerpt("202.3").startswith("The mana value of an object")
    assert rules.excerpt("205") == "The type line is printed directly below the illustration."
    assert rules.keyword_number("Deathtouch") == "702.2"


def test_doc_is_the_official_excerpt_and_gameplay_flag_is_kept(template, rules):
    model = FeatureModelBuilder(template, documenter=RuleDocumenter(rules)).build(
        spec(numeric("mana_value", 0, 7))
    )

    mana_value = attrs(model.get_feature_by_name("Mana Value"))

    assert mana_value["rule"] == "202.3"
    assert mana_value["doc"].startswith("The mana value of an object")
    assert mana_value["gameplay"] is True


def test_apostrophes_are_sanitized_for_uvl(template, rules):
    model = FeatureModelBuilder(template, documenter=RuleDocumenter(rules)).build(
        spec(numeric("mana_value", 0, 7))
    )

    assert "'" not in attrs(model.get_feature_by_name("Mana Value"))["doc"]


def test_non_gameplay_placeholders_are_flagged_and_pruned_by_default(template):
    flags = {
        f.name: attrs(f).get("gameplay")
        for f in template.get_features()
    }
    assert flags["Rarity"] is False and flags["Border"] is False
    assert flags["Type Line"] is True and flags["Text Rules"] is True

    model = FeatureModelBuilder(template).build(spec(categorical("layout", ["normal"])))
    assert model.get_feature_by_name("Rarity") is None


def test_non_gameplay_points_are_kept_when_requested(template):
    model = FeatureModelBuilder(
        template, included_categories=("functional", "collection", "presentation")
    ).build(spec(categorical("layout", ["normal"]), categorical("rarity", ["Rare"], category="collection")))

    assert model.get_feature_by_name("Rarity") is not None
