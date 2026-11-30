"""Structural configuration counting."""

import math

import pytest
from flamapy.metamodels.fm_metamodel.transformations import UVLReader

from mtg_variability.analysis.counting import ConfigurationCounter, extract_domains


def model(tmp_path, text):
    path = tmp_path / "m.uvl"
    path.write_text(text)
    return UVLReader(str(path)).transform()


def test_group_types_are_counted_exactly(tmp_path):
    m = model(tmp_path, """features
\tR
\t\tmandatory
\t\t\tA
\t\toptional
\t\t\tB
\t\tor
\t\t\tC
\t\t\tD
\t\t\tE
""")
    # mandatory A: 1 ; optional B: 2 ; or of 3: 2^3 - 1 = 7  -> 14
    assert ConfigurationCounter(m).count() == 14


def test_alternative_and_cardinality(tmp_path):
    m = model(tmp_path, """features
\tR
\t\talternative
\t\t\tA
\t\t\tB
\t\t\tC
""")
    assert ConfigurationCounter(m).count() == 3
    m = model(tmp_path, """features
\tR
\t\t[1..2]
\t\t\tA
\t\t\tB
\t\t\tC
""")
    assert ConfigurationCounter(m).count() == 3 + 3  # C(3,1) + C(3,2)


def test_integer_domains_and_outliers(tmp_path):
    m = model(tmp_path, """features
\tR
\t\tmandatory
\t\t\tInteger X
\t\t\t\toptional
\t\t\t\t\tXHalf
constraints
\tX => (X >= 0 & X <= 9)
""")
    assert extract_domains(m)["X"].size == 10
    assert ConfigurationCounter(m).count() == 10 * 2  # value x optional half


def test_outlier_range_excludes_regular_range(tmp_path):
    m = model(tmp_path, """features
\tR
\t\tmandatory
\t\t\tV {abstract}
\t\t\t\talternative
\t\t\t\t\tInteger Std
\t\t\t\t\tInteger Out
constraints
\tStd => (Std >= 0 & Std <= 10)
\tOut => (Out >= 5 & Out <= 20)
\tOut => (Out < 0 | Out > 10)
""")
    domains = extract_domains(m)
    assert domains["Out"].size == 10          # 11..20
    assert ConfigurationCounter(m).count() == 11 + 10


def test_log10_of_big_spaces(tmp_path):
    body = "\n".join(f"\t\t\tF{i}" for i in range(200))
    m = model(tmp_path, f"features\n\tR\n\t\tor\n{body}\n")
    assert ConfigurationCounter(m).log10() == pytest.approx(200 * math.log10(2), rel=1e-3)
