"""The number of an ability is a bounded Integer child of the ability."""

import json
from dataclasses import asdict

import pytest
from fm_helpers import spec

from mtg_variability.analysis.counting import ConfigurationCounter, extract_domains
from mtg_variability.analysis.points import collect_points
from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.merging import merge_specifications
from mtg_variability.feature_model.outliers import GapOutlierPolicy
from mtg_variability.feature_model.validation import check_coverage
from mtg_variability.rules import ComprehensiveRules
from mtg_variability.variability.extractors import TextRulesExtractor
from mtg_variability.variability.persistence.specification_writer import compact
from mtg_variability.variability.text_rules import TextRuleClassifier


@pytest.fixture(scope="module")
def classifier(rules_file):
    return TextRuleClassifier.from_rules(ComprehensiveRules.from_file(rules_file))


def _cards(*texts):
    return [{"name": f"C{i}", "type": "Sorcery", "text": t} for i, t in enumerate(texts)]


def _spec(classifier, *texts):
    point = TextRulesExtractor(classifier).extract(_cards(*texts))[0]
    return spec(json.loads(json.dumps(compact(asdict(point)))))        # as written by Phase 2


def _relation(model, name):
    child = model.get_feature_by_name(name)
    relation = next(r for r in child.parent.get_relations() if child in r.children)
    return child.parent.name, relation.card_min


def _domain(model, name):
    domain = extract_domains(model)[name]
    return domain.low, domain.high


def test_mandatory_when_every_card_states_a_number(template, classifier):
    model = FeatureModelBuilder(template).build(_spec(classifier, "Scry 1.", "Scry 3."))
    assert _relation(model, "Spell Scry Value") == ("Spell Scry", 1)
    assert _domain(model, "Spell Scry Value") == (1, 3)
    assert not model.get_feature_by_name("Spell Scry").is_abstract
    assert "Spell Scry" not in {p.name for p in collect_points(model, max_depth=9)}


def test_optional_when_some_card_has_no_fixed_number(template, classifier):
    model = FeatureModelBuilder(template).build(_spec(classifier, "Scry 1.", "Scry X."))
    assert _relation(model, "Spell Scry Value") == ("Spell Scry", 0)


@pytest.mark.parametrize("order", [1, -1])
def test_global_value_is_optional_if_one_expansion_only_has_x(template, classifier, order):
    specs = [_spec(classifier, "Scry 2."), _spec(classifier, "Scry X.")][::order]
    model = FeatureModelBuilder(template).build(merge_specifications(specs))
    assert _relation(model, "Spell Scry Value") == ("Spell Scry", 0)


def test_far_values_do_not_stretch_the_range(template, classifier):
    texts = [f"Target player loses {n} life." for n in ("1", "2", "3", "1,000")]
    model = FeatureModelBuilder(template).build(_spec(classifier, *texts))
    assert _domain(model, "Spell Lose life Value Standard") == (1, 3)
    assert extract_domains(model)["Spell Lose life Value Outlier"].values == {1000}
    assert ConfigurationCounter(model).count_by_name("Spell Lose life") == 4


@pytest.mark.parametrize(("values", "outliers"), [
    ((1, 2, 7), None),                  # a gap, but a small one
    ((1, 5, 10, 13, 20), None),
    ((1, 6, 10, 200), (200,)),
    ((-20, -2, 0, 3), (-20,)),           # each sign on its own
    ((-13, -1, 1, 13), (-13, 13)),
    ((1, 6, 12, 100, 121), (100, 121)),
])
def test_gap_policy(values, outliers):
    split = GapOutlierPolicy().split(dict.fromkeys(values, 1))
    assert (split.outliers if split else None) == outliers


def test_observed_cards_are_accepted_and_other_values_rejected(template, classifier):
    model = FeatureModelBuilder(template).build(_spec(classifier, "Scry 1.", "Scry 3.", "Destroy target creature."))
    base = {"mana_cost": "", "power": "", "toughness": "", "layout": "", "type": "Sorcery"}
    cards = [{**base, "name": "x", "text": t} for t in ("Scry 3.", "Destroy target creature.")]
    assert check_coverage(model, cards, classifier=classifier).accepted == 2
    for text in ("Scry 9.", "Scry X."):       # out of range; every observed card had a number
        assert check_coverage(model, [{**base, "name": "x", "text": text}], classifier=classifier).accepted == 0


def test_signed_modifiers_are_two_bounded_children(template, classifier):
    texts = ("Target creature gets +3/-1 until end of turn.", "Target creature gets -2/-2 until end of turn.")
    model = FeatureModelBuilder(template).build(_spec(classifier, *texts))
    assert _domain(model, "Spell Pump Power Modifier") == (-2, 3)
    assert _domain(model, "Spell Pump Toughness Modifier") == (-2, -1)
    assert not model.get_feature_by_name("Spell Pump").is_abstract
    cards = [{"name": "x", "type": "Sorcery", "text": t} for t in texts]
    assert check_coverage(model, cards, classifier=classifier).accepted == 2
