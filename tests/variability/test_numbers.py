"""Tests for numeric value classification (halves are not reals)."""

import pytest

from mtg_variability.variability.numbers import SplitNumber, split_number


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("3", SplitNumber(3, False)),
        ("3.0", SplitNumber(3, False)),
        ("2.5", SplitNumber(2, True)),
        (".5", SplitNumber(0, True)),
        ("0.5", SplitNumber(0, True)),
        ("3.5", SplitNumber(3, True)),
        ("1000000", SplitNumber(1000000, False)),
    ],
)
def test_split_number(raw, expected):
    assert split_number(raw) == expected


@pytest.mark.parametrize("raw", ["*", "1+*", "2+*", "*²", "7-*", "?", "∞", ""])
def test_symbolic_values_are_not_numbers(raw):
    assert split_number(raw) is None


def test_other_fractions_are_rejected():
    with pytest.raises(ValueError):
        split_number("2.25")
