"""The total of abilities of a card is limited to the most seen on a real card."""

import json
from dataclasses import asdict

import pytest
from flamapy.metamodels.fm_metamodel.transformations import UVLReader, UVLWriter
from fm_helpers import spec

from mtg_variability.analysis.exact_counting import ExactCounter
from mtg_variability.analysis.z3_count import z3_count
from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.constraints.ast_helpers import feature_names
from mtg_variability.feature_model.merging import merge_specifications
from mtg_variability.feature_model.validation import check_coverage
from mtg_variability.variability.extractors import TextRulesExtractor
from mtg_variability.variability.persistence.specification_writer import compact
from mtg_variability.variability.text_rules import TextRuleClassifier

LIMITS = ("abilities_per_card", "patterns_per_card")
# Flying and haste; one triggered ability (dies, draw); two activated ones.
TEXTS = ("Flying, haste", "When this creature dies, draw a card.", "{T}: Draw a card.\n{2}: Scry 1.")


@pytest.fixture
def classifier():
    return TextRuleClassifier(["Flying", "Haste", "Trample"], ["Destroy", "Scry"])


def cards(texts=TEXTS):
    return [{"name": f"C{i}", "type": "Creature", "text": t} for i, t in enumerate(texts)]


def specification(classifier, texts=TEXTS):
    point = TextRulesExtractor(classifier).extract(cards(texts))[0]
    return spec(json.loads(json.dumps(compact(asdict(point)))))        # as written by Phase 2


def limits(model):
    return {c.name: c.ast.root.right.data for c in model.get_constraints() if c.name in LIMITS}


def test_the_limits_are_the_maxima_of_a_single_card(template, classifier):
    profiles = [classifier.classify(c["text"], c["name"], c["type"]) for c in cards()]
    assert [p.ability_total for p in profiles] == [2, 1, 2]

    model = FeatureModelBuilder(template).build(specification(classifier))
    assert limits(model) == {"abilities_per_card": 2,
                             "patterns_per_card": max(p.pattern_total for p in profiles)}


def test_a_card_over_the_limit_is_rejected_and_the_observed_ones_accepted(template, classifier):
    model = FeatureModelBuilder(template).build(specification(classifier))
    assert check_coverage(model, cards(), classifier=classifier).ratio == 1.0

    # each group is within its own cardinality, but the card has three abilities
    over = cards(["Flying, haste\nWhen this creature dies, draw a card."])
    assert check_coverage(model, over, classifier=classifier).accepted == 0
    model.ctcs = [c for c in model.ctcs if c.name not in LIMITS]
    assert check_coverage(model, over, classifier=classifier).accepted == 1


def test_the_limits_survive_the_uvl_file_and_reduce_the_space(template, classifier, tmp_path):
    model = FeatureModelBuilder(template).build(specification(classifier))
    UVLWriter(str(tmp_path / "m.uvl"), model).transform()
    read = UVLReader(str(tmp_path / "m.uvl")).transform()

    space = ExactCounter(read).subtree_count("Text Rules")
    assert space == ExactCounter(model).subtree_count("Text Rules")
    assert space == z3_count(read, "Text Rules", space, 10**5)
    read.ctcs = [c for c in read.ctcs if "SUM" not in str(c.ast)]
    assert space < ExactCounter(read).subtree_count("Text Rules")


def test_the_global_model_takes_the_largest_limit_of_the_expansions(template, classifier):
    small, large = specification(classifier, TEXTS[1:2]), specification(classifier)
    for order in ([small, large], [large, small]):
        model = FeatureModelBuilder(template).build(merge_specifications(order))
        assert limits(model)["abilities_per_card"] == 2


def test_excluded_categories_do_not_break_the_limits(template, classifier):
    builder = FeatureModelBuilder(template, exclude_features=["Keyword Abilities"])
    model = builder.build(specification(classifier))
    names = {f.name for f in model.get_features()}
    assert set(limits(model)) == set(LIMITS)
    assert all(feature_names(c.ast.root) <= names for c in model.get_constraints())
    assert check_coverage(model, cards(TEXTS[1:]), classifier=classifier).ratio == 1.0


def test_specifications_without_the_maxima_add_no_limit(template, classifier):
    old = specification(classifier)
    old["variation_points"][0].pop("statistics")
    assert limits(FeatureModelBuilder(template).build(old)) == {}
