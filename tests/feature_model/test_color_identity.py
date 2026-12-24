"""Every color of the identity has a cause, and every cause is in the identity (202.2, 305.6, 903.4)."""

import json
from dataclasses import asdict

import pytest
from flamapy.metamodels.fm_metamodel.transformations import UVLReader, UVLWriter
from fm_helpers import spec

from mtg_variability.analysis.exact_counting import ExactCounter
from mtg_variability.analysis.z3_count import z3_count
from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.validation import check_coverage
from mtg_variability.variability.characteristics import add_characteristics
from mtg_variability.variability.extractors import (
    CategoricalExtractor, ManaCostExtractor, MultiValueExtractor, TextRulesExtractor, TypeSystemExtractor,
)
from mtg_variability.variability.persistence.specification_writer import compact
from mtg_variability.variability.taxonomy.loader import load_taxonomy
from mtg_variability.variability.text_rules import TextRuleClassifier


def card(type_, cost="", colors="", identity="", text="", layout="normal"):
    values = {"type": type_, "mana_cost": cost, "text": text, "layout": layout, "name": "Card"}
    for column, symbols in (("colors", colors), ("color_identity", identity)):
        values[column] = str(list(symbols)) if symbols else ""
    return values


FLYING = "Flying"
CARDS = [
    card("Creature", "{W}", "W", "W", FLYING),
    card("Creature", "{W}", "W", "W"),
    card("Creature", "{R}", "R", "R"),
    card("Creature", "{W}", "W", "RW", "{R}: Destroy target creature."),
    card("Creature", "{R/W}", "RW", "RW"),
    card("Creature", "{R}", "", "R", "Devoid (This card has no color.)"),
    card("Creature", "{C/W}", "", "W", "Devoid (This card has no color.)"),         # as Ulalek, Fused Atrocity
    card("Instant", "{R}", "", "R", "Card is colorless.\nDestroy target creature."),
    card("Land — Mountain", "", "", "R", "({T}: Add {R}.)"),
    card("Creature // Creature", "{W}", "W", "RW", FLYING, layout="transform"),     # the back face is red
]


@pytest.fixture
def classifier():
    return TextRuleClassifier(["Flying", "Devoid"], ["Destroy"])


@pytest.fixture
def model(template, taxonomy_file, classifier):
    extractors = [
        CategoricalExtractor(attribute="layout", category="functional", keep_constant=True),
        MultiValueExtractor(attribute="colors"), MultiValueExtractor(attribute="color_identity"),
        TypeSystemExtractor(taxonomy=load_taxonomy(taxonomy_file)), ManaCostExtractor(attribute="mana_cost"),
        TextRulesExtractor(classifier),
    ]
    points = add_characteristics([p for e in extractors for p in e.extract(CARDS)], CARDS, extractors)
    return FeatureModelBuilder(template).build(spec(*(json.loads(json.dumps(compact(asdict(p)))) for p in points)))


def accepts(model, card_, classifier):
    return check_coverage(model, [card_], classifier=classifier).accepted == 1


def test_the_colors_of_the_symbols_of_the_text(classifier):
    text = "{R}, {T}: Add {G/W}. (Then {B}.)\\n//\\n{2/U}: Draw a card. Pay {G/P}{C}{X}."
    assert classifier.classify(text).mana_colors == {"Red", "Green", "White", "Blue"}


def test_a_spell_that_defines_its_color_has_a_static_ability(classifier):
    profile = classifier.classify(CARDS[7]["text"], "Card", "Instant")
    assert profile.categories["static_abilities"].groups["static_pattern"] == {"Characteristic-defining"}
    assert profile.categories["spell_abilities"].count == 1


def test_real_cards_are_accepted(model, classifier):
    assert [accepts(model, c, classifier) for c in CARDS] == [True] * len(CARDS)


@pytest.mark.parametrize("wrong", [
    card("Creature", "{W}", "W", "RW"),                                        # red without a cause
    card("Creature", "{W}", "W", "RW", FLYING),                                # nor does other text explain it
    card("Creature", "{W}", "W", "W", "{R}: Destroy target creature."),        # the red symbol is missing
    card("Creature", "{R/W}", "W", "RW"),                                      # a hybrid symbol gives its colors
    card("Creature", "{W}", "W", "R"),                                         # the color of the cost is missing
    card("Creature", "{W}", "R", "RW"),                                        # it is not white
    card("Land — Mountain"),                                                   # its {R} is missing
])
def test_cards_against_the_rules_are_rejected(model, classifier, wrong):
    assert not accepts(model, wrong, classifier)


def test_the_count_is_exact(model, tmp_path):
    UVLWriter(str(tmp_path / "m.uvl"), model).transform()
    read = UVLReader(str(tmp_path / "m.uvl")).transform()
    space = ExactCounter(read).count()
    assert 0 < space == z3_count(read, read.root.name, space, 10**5)
