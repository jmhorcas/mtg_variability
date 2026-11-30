"""Exact space sizes, scientific notation, variation points and Z3 cross-check."""

import pytest
from flamapy.metamodels.fm_metamodel.transformations import UVLReader
from flamapy.metamodels.z3_metamodel.operations import Z3ConfigurationsNumber
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3

from mtg_variability.analysis import dictionary
from mtg_variability.analysis.counting import ConfigurationCounter
from mtg_variability.analysis.formatting import log10_percent, percent_sci, sci
from mtg_variability.analysis.points import collect_points
from mtg_variability.analysis.z3_count import z3_count


def read(tmp_path, text):
    path = tmp_path / "m.uvl"
    path.write_text(text)
    return UVLReader(str(path)).transform()


MODEL = """features
\tR
\t\tmandatory
\t\t\tCost {abstract}
\t\t\t\tmandatory
\t\t\t\t\tInteger A
\t\t\t\t\tInteger B
\t\toptional
\t\t\tT {abstract}
\t\t\t\tor
\t\t\t\t\tX
\t\t\t\t\tY
constraints
\tA => (A >= 0 & A <= 3)
\tB => (B >= 0 & B <= 2)
\tA >= B
"""


def test_scientific_notation_is_exact_and_readable():
    assert sci(16800) == "1.68 x 10^4"
    assert sci(0) == "0"
    assert sci(10**399 + 5) == "1 x 10^399"
    assert percent_sci(27053, 10**399) == "2.71 x 10^-393 %"
    assert percent_sci(5, 10) == "5 x 10^1 %"
    assert log10_percent(10, 100) == pytest.approx(1.0)


def test_big_counts_are_python_integers_not_floats(tmp_path):
    body = "\n".join(f"\t\t\tF{i}" for i in range(400))
    space = ConfigurationCounter(read(tmp_path, f"features\n\tR\n\t\tor\n{body}\n")).count()

    assert isinstance(space, int) and space == 2**400 - 1


def test_z3_plugin_agrees_with_structural_counter_when_no_relational_constraint(tmp_path):
    model = read(tmp_path, MODEL.replace("\tA >= B\n", ""))
    counter = ConfigurationCounter(model)

    for name in ("Cost", "T"):
        structural = counter.count_by_name(name)
        assert z3_count(model, name, structural, limit=1000) == structural


def test_z3_counts_constraints_internal_to_the_point(tmp_path):
    model = read(tmp_path, MODEL)           # A >= B removes pairs with A < B
    structural = ConfigurationCounter(model).count_by_name("Cost")
    with_constraints = z3_count(model, "Cost", structural, limit=1000)

    assert structural == 4 * 3
    assert with_constraints == 4 * 3 - 3     # pairs (0,1), (0,2), (1,2)


def test_z3_count_is_skipped_above_the_limit(tmp_path):
    model = read(tmp_path, MODEL)

    assert z3_count(model, "Cost", structural=10**6, limit=1000) is None


def test_whole_model_count_is_enumerated_by_the_plugin(tmp_path):
    model = read(tmp_path, MODEL.replace("\tA >= B\n", ""))

    assert Z3ConfigurationsNumber().execute(FmToZ3(model).transform()).get_result() == \
        ConfigurationCounter(model).count()


def test_variation_points_are_the_features_with_children(tmp_path):
    points = {p.path: p for p in collect_points(read(tmp_path, MODEL))}

    assert set(points) == {"Cost", "T"}
    assert points["T"].kind == "or" and points["Cost"].kind == "mandatory"


def test_every_documented_column_has_a_description():
    for columns in dictionary.FILES.values():
        names = [c for c, _ in columns]
        assert len(names) == len(set(names))
        assert all(len(d.split()) >= 2 for _, d in columns)
    assert all(len(t) > 5 and len(d) > 60 for t, d in dictionary.CHARTS.values())
