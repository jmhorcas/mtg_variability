"""Tests for the coverage check."""

from fm_helpers import categorical, numeric, spec

from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.validation import check_coverage


def _model(template):
    return FeatureModelBuilder(template).build(
        spec(numeric("mana_value", 0, 3), categorical("layout", ["normal"]))
    )


def test_cards_inside_the_model_are_accepted_and_outside_are_rejected(template):
    cards = [
        {"name": "Inside", "type": "Land", "cmc": "0.0", "layout": "normal"},
        {"name": "Too expensive", "type": "Land", "cmc": "9.0", "layout": "normal"},
    ]

    report = check_coverage(_model(template), cards)

    assert (report.total, report.accepted) == (2, 1)
    assert report.rejected_examples == ["Too expensive"]
    assert report.ratio == 0.5
