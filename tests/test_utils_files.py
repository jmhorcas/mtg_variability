"""Ordering prefixes, ASCII-safe UVL text, timing reports."""

import pytest

from mtg_variability.feature_model import uvl_text
from mtg_variability.utils.expansion_files import (
    find_prefixed, index_of_csv, indexed_name, split_stem,
)
from mtg_variability.utils.reporting import TimingReport


def test_indexed_names_round_trip():
    assert indexed_name(1, "LEA", "json") == "0001-LEA.json"
    assert indexed_name(None, "LEA", "uvl") == "LEA.uvl"
    assert split_stem("0012-2ED") == (12, "2ED")
    assert split_stem("ALL_EXPANSIONS") == (None, "ALL_EXPANSIONS")
    assert index_of_csv("data/0003-2ED-Unlimited Edition.csv") == 3
    with pytest.raises(ValueError):
        indexed_name(1, "../x", "json")


def test_find_prefixed_accepts_prefixed_and_plain(tmp_path):
    (tmp_path / "0002-LEB.json").write_text("{}")
    (tmp_path / "LEA.json").write_text("{}")
    assert find_prefixed(tmp_path, "LEB", "json").name == "0002-LEB.json"
    assert find_prefixed(tmp_path, "LEA", "json").name == "LEA.json"
    assert find_prefixed(tmp_path, "XXX", "json") is None


def test_text_is_ascii_and_grammar_safe():
    text = uvl_text.attribute_string("An object\u2019s \u201cname\u201d \u2013 cost\u2026 \u221e \u00b2")
    assert text.isascii() and "'" not in text
    assert uvl_text.feature_name('B.F.M. "x"') == "BFM x"
    assert uvl_text.feature_name("\u00c9volve") == "Evolve"


def test_timing_report_writes_csv(tmp_path):
    report = TimingReport()
    with report.measure("phase3", "LEA", "build", cards=3):
        pass
    with pytest.raises(RuntimeError):
        with report.measure("phase3", "LEA", "write"):
            raise RuntimeError("boom")          # the row is kept anyway

    path = report.write_csv(tmp_path / "t.csv")
    lines = path.read_text().splitlines()

    assert lines[0] == "phase,scope,step,seconds,details"
    assert len(lines) == 3 and "cards=3" in lines[1]
    assert report.total("phase3", "build") >= 0
