"""Power/toughness: halves are an optional child, symbols are alternatives."""

import pytest
from flamapy.metamodels.configuration_metamodel.models.configuration import Configuration
from flamapy.metamodels.z3_metamodel.operations import Z3SatisfiableConfiguration
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3

from fm_helpers import numeric, spec
from mtg_variability.feature_model import naming
from mtg_variability.feature_model.builder import FeatureModelBuilder


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("*", "Power Star"),
        ("1+*", "Power 1 Plus Star"),
        ("2+*", "Power 2 Plus Star"),
        ("*+1", "Power Star Plus 1"),
        ("7-*", "Power 7 Minus Star"),
        ("*²", "Power Star Squared"),
        ("∞", "Power Infinity"),
        ("?", "Power Unknown"),
    ],
)
def test_special_value_names(raw, name):
    assert naming.special_value_name("Power", raw) == name


def _model(template):
    power = {
        **numeric("power", 0, 6, missing=2),
        "statistics": {"numeric_minimum": 0, "numeric_maximum": 6,
                       "half_values": True, "special_values": ["*", "1+*"]},
    }
    toughness = {
        **numeric("toughness", 1, 6, missing=2),
        "statistics": {"numeric_minimum": 1, "numeric_maximum": 6,
                       "special_values": ["*"]},
    }
    return FeatureModelBuilder(template).build(spec(power, toughness))


def _accepts(model, selected):
    config = {f.name: False for f in model.get_features()}   # numeric ones too (absent = free for Z3)
    config.update(selected)
    op = Z3SatisfiableConfiguration()
    op.set_configuration(Configuration(config))
    return op.execute(FmToZ3(model).transform()).get_result()


BASE = {
    "MTG Card": True, "Type Line": True, "Layout": True, "Colors": True,
    "Color Identity": True, "Mana Value": 0, "PowerToughness": True,
    "Power": True, "Toughness": True,
}


def test_half_values_and_symbols_are_valid_configurations(template):
    model = _model(template)

    assert _accepts(model, {**BASE, "Power value": 3, "Power value Half": True,
                            "Toughness value": 2})
    assert _accepts(model, {**BASE, "Power 1 Plus Star": True, "Toughness value": 4})


def test_bounds_do_not_apply_to_deselected_integer(template):
    """Toughness '*' is valid although the integer bound is >= 1."""
    model = _model(template)

    assert _accepts(model, {**BASE, "Power value": 0, "Toughness Star": True})
    assert not _accepts(model, {**BASE, "Power value": 0, "Toughness value": 0})
