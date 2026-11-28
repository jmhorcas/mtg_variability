"""Tests for derived constraint rules, checked against the Z3 backend."""

from flamapy.metamodels.configuration_metamodel.models.configuration import (
    Configuration,
)
from flamapy.metamodels.z3_metamodel.operations import Z3SatisfiableConfiguration
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3

from mtg_variability.feature_model.builder import FeatureModelBuilder

from fm_helpers import categorical, numeric, spec


def _accepts(model, selected):
    """Closed-world check: unlisted Boolean features are deselected."""
    configuration = {
        f.name: False for f in model.get_features() if not f.is_numerical()
    }
    configuration.update(selected)
    operation = Z3SatisfiableConfiguration()
    operation.set_configuration(Configuration(configuration))
    return operation.execute(FmToZ3(model).transform()).get_result()


def _model(template):
    mana_cost = {
        "name": "mana_cost",
        "category": "functional",
        "total_observations": 10,
        "missing_observations": 2,
        "child_points": [
            numeric("generic", 0, 5),
            numeric("white", 0, 2),
        ],
    }
    return FeatureModelBuilder(template).build(
        spec(
            numeric("mana_value", 0, 7, total=10),
            mana_cost,
            categorical("colors", ["W"], missing=3),
            categorical("color_identity", ["W"], missing=3),
            categorical("layout", ["normal"]),
        )
    )


BASE = {"MTG Card": True, "Type Line": True, "Layout": True, "normal": True}


def test_mana_value_equals_sum_of_cost_components(template):
    model = _model(template)
    cost = {
        **BASE, "Mana Cost": True, "Generic Mana": 2, "White Mana": 0,
    }

    assert _accepts(model, {**cost, "Mana Value": 2})
    assert not _accepts(model, {**cost, "Mana Value": 3})


def test_mana_value_is_zero_without_mana_cost(template):
    model = _model(template)

    assert _accepts(model, {**BASE, "Mana Value": 0})
    assert not _accepts(model, {**BASE, "Mana Value": 1})


def test_colored_mana_requires_color_identity(template):
    model = _model(template)
    cost = {
        **BASE, "Mana Cost": True, "Generic Mana": 0, "White Mana": 1,
        "Mana Value": 1,
    }

    assert not _accepts(model, cost)
    assert _accepts(
        model,
        {**cost, "Color Identity": True, "Color Identity White": True},
    )
