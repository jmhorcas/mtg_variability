"""Tests for NumericExtractor."""

import pytest

from mtg_variability.variability.extractors import NumericExtractor


def _records(*values):
    return [{"name": f"Card {i}", "cmc": v} for i, v in enumerate(values)]


def test_extracts_integral_bounds_from_float_strings():
    (point,) = NumericExtractor("cmc", point_name="mana_value").extract(
        _records("0.0", "3.0", "7.0")
    )

    assert point.name == "mana_value"
    assert point.source_attributes == ("cmc",)
    assert point.statistics.numeric_minimum == 0
    assert point.statistics.numeric_maximum == 7
    assert isinstance(point.statistics.numeric_maximum, int)
    assert [v.name for v in point.variants] == ["0", "3", "7"]


def test_half_values_are_flagged_not_real():
    (point,) = NumericExtractor("cmc").extract(_records("0.5", "2.0"))

    assert point.statistics.numeric_minimum == 0
    assert point.statistics.numeric_maximum == 2
    assert point.statistics.half_values is True


def test_missing_values_are_counted():
    (point,) = NumericExtractor("cmc").extract(_records("1.0", "", "2.0"))

    assert point.total_observations == 3
    assert point.missing_observations == 1


def test_non_numeric_values_are_special_values():
    (point,) = NumericExtractor("cmc").extract(_records("1", "X"))

    assert point.statistics.special_values == ("X",)


def test_no_observations_produce_no_point():
    assert NumericExtractor("cmc").extract(_records("", "")) == ()


def test_rejects_empty_attribute():
    with pytest.raises(ValueError):
        NumericExtractor("  ")
