"""Only the combinations of card types seen on a real card are admitted."""

import json
from dataclasses import asdict
from itertools import combinations

import pytest
from flamapy.metamodels.fm_metamodel.transformations import UVLReader, UVLWriter
from fm_helpers import spec

from mtg_variability.analysis.exact_counting import ExactCounter
from mtg_variability.analysis.z3_count import z3_count
from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.constraints.ast_helpers import feature_names
from mtg_variability.feature_model.merging import merge_specifications
from mtg_variability.feature_model.validation import check_coverage
from mtg_variability.variability.extractors import TypeSystemExtractor
from mtg_variability.variability.persistence.specification_writer import compact
from mtg_variability.variability.taxonomy.loader import load_taxonomy

TYPES = ("Artifact", "Creature", "Enchantment", "Instant", "Kindred", "Planeswalker")
PAIRS = ("Artifact Creature", "Artifact Enchantment", "Creature Enchantment")
# Every pair of the first three types, but not the three; kindred always with another type.
LINES = ("Artifact", "Creature", "Enchantment", "Instant", "Planeswalker", *PAIRS, "Kindred Instant")


def cards(lines):
    return [{"name": f"C{i}", "type": line} for i, line in enumerate(lines)]


@pytest.fixture
def specification(taxonomy_file):
    extractor = TypeSystemExtractor(taxonomy=load_taxonomy(taxonomy_file))

    def build(lines):
        return written_by_phase_2(extractor.extract(cards(lines))[0])

    return build


def written_by_phase_2(point):
    return spec(json.loads(json.dumps(compact(asdict(point)))))


def accepted(model, size=3):
    """Combinations of up to ``size`` types that the model accepts."""
    types = [t for t in TYPES if model.get_feature_by_name(t)]
    lines = [" ".join(c) for n in range(1, size + 1) for c in combinations(types, n)]
    return {frozenset(line.split()) for line in lines if check_coverage(model, cards([line])).accepted}


def observed(lines):
    return {frozenset(line.split()) for line in lines}


@pytest.mark.parametrize("lines", [
    LINES,
    (*LINES, "Artifact Creature Enchantment"),
    ("Artifact Creature Enchantment", "Instant"),        # parts of a triple never seen alone
    ("Kindred Instant", "Creature"),
])
def test_exactly_the_observed_combinations_are_accepted(template, specification, lines, tmp_path):
    model = FeatureModelBuilder(template).build(specification(lines))
    assert accepted(model) == observed(lines)

    UVLWriter(str(tmp_path / "m.uvl"), model).transform()
    read = UVLReader(str(tmp_path / "m.uvl")).transform()
    assert accepted(read) == observed(lines)
    assert ExactCounter(read).subtree_count("Card Types") == len(set(lines))
    assert z3_count(read, "Card Types", len(set(lines)), 1000) == len(set(lines))


def test_the_global_model_accepts_the_combinations_of_every_expansion(template, specification):
    first, second = ("Creature", "Planeswalker"), ("Artifact Creature", "Artifact", "Kindred Instant")
    for order in ([first, second], [second, first]):
        model = FeatureModelBuilder(template).build(merge_specifications([specification(x) for x in order]))
        assert accepted(model) == observed(first + second)


def test_an_expansion_without_the_data_leaves_the_global_model_open(template, specification):
    old = specification(("Creature", "Planeswalker"))
    for child in old["variation_points"][0]["child_points"]:
        child["statistics"].pop("combinations", None)
    for order in ([old, specification(LINES)], [specification(LINES), old]):
        model = FeatureModelBuilder(template).build(merge_specifications(order))
        assert frozenset(("Creature", "Planeswalker")) in accepted(model, 2)


def test_an_excluded_type_is_left_out_of_the_constraints(template, specification):
    model = FeatureModelBuilder(template, exclude_features=["Creature"]).build(specification(LINES))
    names = {f.name for f in model.get_features()}
    assert all(feature_names(c.ast.root) <= names for c in model.get_constraints())
    assert frozenset(("Artifact", "Enchantment")) in accepted(model)
    assert frozenset(("Artifact", "Planeswalker")) not in accepted(model)
