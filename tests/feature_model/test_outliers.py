"""Outliers of numeric features are modeled apart, as an alternative."""

import sys
from pathlib import Path

import pytest
from flamapy.metamodels.configuration_metamodel.models.configuration import Configuration
from flamapy.metamodels.z3_metamodel.operations import Z3SatisfiableConfiguration
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3

from flamapy.metamodels.fm_metamodel.transformations import UVLReader

from fm_helpers import spec

sys.path.insert(0, str(Path(__file__).parents[2]))

from phase3_featuremodel import write_feature_model  # noqa: E402

from mtg_variability.analysis.counting import ConfigurationCounter
from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.outliers import (
    NoOutliers,
    OutlierSplit,
    TukeyOutlierPolicy,
)

DISTRIBUTION = {0: 100, 1: 300, 2: 500, 3: 400, 4: 300, 5: 200, 6: 100, 7: 50, 8: 20,
                15: 1, 1000000: 1}


def test_tukey_splits_far_values():
    assert TukeyOutlierPolicy().split(DISTRIBUTION) == OutlierSplit(0, 8, (15, 1000000))


def test_no_outliers_in_a_compact_distribution():
    assert TukeyOutlierPolicy().split({1: 50, 2: 50, 3: 50}) is None


def test_frequent_far_values_are_a_mode_not_outliers():
    assert TukeyOutlierPolicy().split({1: 100, 2: 100, 3: 100, 30: 40}) is None


def test_zero_iqr_reports_no_outliers():
    """Rare variants of an almost-constant feature are not outliers."""
    assert TukeyOutlierPolicy().split({0: 990, 1: 5, 2: 3, 3: 2}) is None


def test_policy_arguments_are_validated():
    with pytest.raises(ValueError):
        TukeyOutlierPolicy(k=0)


def _mana_value(weights):
    return {
        "name": "mana_value", "category": "functional", "total_observations": sum(weights.values()),
        "missing_observations": 0,
        "variants": [{"name": str(v), "occurrences": w} for v, w in weights.items()],
        "statistics": {"numeric_minimum": min(weights), "numeric_maximum": max(weights)},
    }


def _accepts(model, selected):
    config = {f.name: False for f in model.get_features()}   # numeric ones too (absent = free for Z3)
    config.update(selected)
    op = Z3SatisfiableConfiguration()
    op.set_configuration(Configuration(config))
    return op.execute(FmToZ3(model).transform()).get_result()


BASE = {"MTG Card": True, "Mana Value": True}


def test_outliers_become_an_alternative_feature(template):
    model = FeatureModelBuilder(template).build(spec(_mana_value(DISTRIBUTION)))
    group = model.get_feature_by_name("Mana Value")

    assert group.is_abstract
    assert {c.name for c in group.get_children()} == {
        "Mana Value Standard", "Mana Value Outlier",
    }
    relation = group.get_relations()[0]
    assert (relation.card_min, relation.card_max) == (1, 1)
    outlier = {a.name: a.default_value for a in
               model.get_feature_by_name("Mana Value Outlier").get_attributes()}
    assert outlier["core_range"] == "0..8"


def test_outliers_admit_only_the_observed_values(template):
    model = FeatureModelBuilder(template).build(spec(_mana_value(DISTRIBUTION)))

    assert _accepts(model, {**BASE, "Mana Value Standard": 5})
    assert _accepts(model, {**BASE, "Mana Value Outlier": 1000000})
    assert not _accepts(model, {**BASE, "Mana Value Standard": 15})   # outside regular
    assert _accepts(model, {**BASE, "Mana Value Outlier": 15})
    assert not _accepts(model, {**BASE, "Mana Value Outlier": 5})     # inside regular
    assert not _accepts(model, {**BASE, "Mana Value Outlier": 16})    # in the gap: nobody has it
    assert not _accepts(model, {**BASE, "Mana Value Standard": 2, "Mana Value Outlier": 20})


def test_disabling_outliers_keeps_a_single_integer(template):
    model = FeatureModelBuilder(template, outlier_policy=NoOutliers()).build(
        spec(_mana_value(DISTRIBUTION))
    )

    feature = model.get_feature_by_name("Mana Value")
    assert feature.is_numerical()
    assert model.get_feature_by_name("Mana Value Outlier") is None


def test_outliers_do_not_inflate_the_space(template):
    """Regular 0..8 plus the two outlying values, not every integer up to 1000000."""
    model = FeatureModelBuilder(template).build(spec(_mana_value(DISTRIBUTION)))

    assert ConfigurationCounter(model).count() == 9 + 2


def test_a_single_and_a_negative_outlier_survive_writing_and_reading(template, tmp_path):
    weights = {**{v: 100 for v in range(1, 9)}, -40: 1}
    path = tmp_path / "m.uvl"
    write_feature_model(FeatureModelBuilder(template).build(spec(_mana_value(weights))), path)
    model = UVLReader(str(path)).transform()

    assert ConfigurationCounter(model).count() == 8 + 1
    assert _accepts(model, {**BASE, "Mana Value Outlier": -40})
    assert not _accepts(model, {**BASE, "Mana Value Outlier": -39})


def test_two_extreme_cards_of_a_small_set_are_outliers():
    """UNH: two cards of 168 cost 1000000, over the share that the fences tolerate."""
    from mtg_variability.feature_model.outliers import TukeyOutlierPolicy, default_outlier_policy

    weights = {0: 7, 1: 17, 2: 29, 3: 48, 4: 36, 5: 14, 6: 6, 8: 4, 10: 1, 13: 1, 15: 2, 1000000: 2}
    assert TukeyOutlierPolicy().split(weights) is None
    split = default_outlier_policy().split(weights)
    assert (split.core_minimum, split.core_maximum, split.outliers) == (0, 15, (1000000,))
