"""A general characteristic is only admitted with the card types that have it on real cards."""

import csv

import pytest
from flamapy.metamodels.fm_metamodel.transformations import UVLReader, UVLWriter

from mtg_variability.analysis.exact_counting import ExactCounter
from mtg_variability.analysis.z3_count import z3_count
from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.constraints.ast_helpers import feature_names
from mtg_variability.feature_model.merging import merge_specifications
from mtg_variability.feature_model.specification_loader import SpecificationLoader
from mtg_variability.feature_model.validation import CardConfigurationEncoder, check_coverage
from mtg_variability.variability.extractors import (
    ExtractorRegistry, ManaCostExtractor, MultiValueExtractor, TextRulesExtractor, TypeSystemExtractor,
)
from mtg_variability.variability.persistence.csv_reader import CSVCardDatasetReader
from mtg_variability.variability.persistence.specification_writer import JSONSpecificationWriter
from mtg_variability.variability.pipeline import VariabilityPipeline
from mtg_variability.variability.taxonomy.loader import load_taxonomy
from mtg_variability.variability.text_rules import TextRuleClassifier

COLUMNS = ("name", "type", "mana_cost", "colors", "text")
FLYING = "Flying"
DRAW = "Draw a card."


def card(name, type_, cost="", text="", colors=""):
    return dict(zip(COLUMNS, (name, type_, cost, colors, text)))


CARDS = [
    card("Bird", "Creature", "{U}", FLYING, "['U']"),
    card("Robot", "Artifact Creature", "{0}"),
    card("Study", "Sorcery", "{U}", DRAW, "['U']"),
    card("Field", "Land"),
]


@pytest.fixture
def specification(taxonomy_file, tmp_path):
    classifier = TextRuleClassifier(["Flying"], ["Destroy"])
    registry = ExtractorRegistry([
        MultiValueExtractor(attribute="colors"), TypeSystemExtractor(taxonomy=load_taxonomy(taxonomy_file)),
        ManaCostExtractor(attribute="mana_cost"), TextRulesExtractor(classifier),
    ])
    pipeline = VariabilityPipeline(CSVCardDatasetReader(), registry, JSONSpecificationWriter())

    def build(cards, code="TST"):
        source = tmp_path / f"{code}.csv"
        with source.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, COLUMNS)
            writer.writeheader()
            writer.writerows(cards)
        folder = tmp_path / code
        folder.mkdir(exist_ok=True)
        pipeline.run(source, folder / f"0001-{code}.json", code, code)
        return next(iter(SpecificationLoader(folder).load_all()))

    build.classifier = classifier
    return build


def accepts(model, card_, classifier):
    return check_coverage(model, [card_], classifier=classifier).accepted == 1


def by_type(model):
    return {c.name: feature_names(c.ast.root.right) for c in model.get_constraints() if c.name.endswith("_card_types")}


def test_the_card_types_of_each_characteristic(template, specification):
    model = FeatureModelBuilder(template).build(specification(CARDS))
    assert by_type(model) == {
        "colors_card_types": {"Creature", "Sorcery"},
        "keyword_abilities_card_types": {"Creature"},
        "mana_cost_card_types": {"Creature", "Sorcery"},     # {0} is also a cost
        "spell_abilities_card_types": {"Sorcery"},
    }


def test_real_cards_are_accepted_and_foreign_characteristics_rejected(template, specification):
    model = FeatureModelBuilder(template).build(specification(CARDS))
    assert all(accepts(model, c, specification.classifier) for c in CARDS)
    flying_spell = card("Odd", "Sorcery", "{U}", FLYING, "['U']")
    assert not accepts(model, flying_spell, specification.classifier)
    model.ctcs = [c for c in model.ctcs if c.name != "keyword_abilities_card_types"]
    assert accepts(model, flying_spell, specification.classifier)


def test_the_count_is_exact_with_these_constraints(template, specification, tmp_path):
    model = FeatureModelBuilder(template).build(specification(CARDS))
    UVLWriter(str(tmp_path / "m.uvl"), model).transform()
    read = UVLReader(str(tmp_path / "m.uvl")).transform()
    space = ExactCounter(read).count()
    assert 0 < space == z3_count(read, read.root.name, space, 10**5)


def test_the_global_model_admits_the_card_types_of_every_expansion(template, specification):
    other = [card("Wisp", "Enchantment", "{U}", FLYING, "['U']")]
    specs = [specification(CARDS), specification(other, "OTH")]
    for order in (specs, specs[::-1]):
        model = FeatureModelBuilder(template).build(merge_specifications(order))
        assert by_type(model)["keyword_abilities_card_types"] == {"Creature", "Enchantment"}
        assert all(accepts(model, c, specification.classifier) for c in CARDS + other)


@pytest.mark.parametrize("separate", [False, True])       # in the same expansion or in its own one
def test_cards_without_card_types_are_still_accepted(template, specification, separate):
    odd = [card("Odd", "Hero", "{U}", FLYING, "['U']")]
    spec = (merge_specifications([specification(CARDS), specification(odd, "ODD")])
            if separate else specification(CARDS + odd))
    model = FeatureModelBuilder(template).build(spec)
    allowed = by_type(model)["keyword_abilities_card_types"]
    assert {"Creature", "Sorcery", "Land"} <= allowed      # Creature | !(Sorcery | Land ...)
    if not separate:
        assert accepts(model, odd[0], specification.classifier)
    assert not accepts(model, card("Bad", "Sorcery", "{U}", FLYING, "['U']"), specification.classifier)


def test_an_old_specification_adds_no_constraint(template, specification):
    old = specification(CARDS)
    for point in old["variation_points"]:
        for child in point.get("child_points", []):
            child.get("statistics", {}).pop("characteristics", None)
    assert by_type(FeatureModelBuilder(template).build(old)) == {}
    for order in ([old, specification(CARDS, "NEW")], [specification(CARDS, "NEW"), old]):
        assert by_type(FeatureModelBuilder(template).build(merge_specifications(order))) == {}


def test_an_excluded_card_type_leaves_no_dangling_constraint(template, specification):
    model = FeatureModelBuilder(template, exclude_features=["Creature"]).build(specification(CARDS))
    names = {f.name for f in model.get_features()}
    assert all(feature_names(c.ast.root) <= names for c in model.get_constraints())
    assert by_type(model) == {"spell_abilities_card_types": {"Sorcery"}}


def test_words_of_the_type_line_are_read_as_in_phase_2(template, specification):
    """The same subtype word belongs to each card type on its own; capitals do not matter."""
    cards = [
        card("Ship", "Artifact — Spacecraft"), card("Hotel", "Plane — Spacecraft"),
        card("Den", "Land — Locus"), card("Swarm", "Creature — Insect Locus"),
        card("Fire", "Elemental Instant — Fire"), card("small", "instant"), card("Totem", "Creature — Elemental"),
    ]
    model = FeatureModelBuilder(template).build(specification(cards))
    encoder = CardConfigurationEncoder(model, specification.classifier)
    chosen = {c["name"]: set(encoder.selection(c)) for c in cards}
    assert "Spacecraft" in chosen["Ship"] and "Artifact" not in chosen["Hotel"]
    assert "Spacecraft (Planar)" in chosen["Hotel"]
    assert "Locus" in chosen["Den"] and "Land" not in chosen["Swarm"]
    assert "Elemental" not in chosen["Fire"] and "Instant" in chosen["small"]
    assert all(accepts(model, c, specification.classifier) for c in cards)
