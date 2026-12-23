"""Restricting Phases 2-4 to some Scryfall set types."""

import pytest

from mtg_variability.config import PipelineConfig
from mtg_variability.utils.set_types import allowed_codes, read_set_types

CATALOG = "code,name,release_date,type\nLEA,Alpha,1993-08-05,core\nARN,Arabian Nights,1993-12-17,expansion\nPLG,Promo,1995-01-01,promo\nYMID,Alchemy,2021-12-09,alchemy\n"


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "all_expansions.csv"
    path.write_text(CATALOG, encoding="utf-8")
    return path


def test_types_are_read_per_code(catalog):
    assert read_set_types(catalog)["ARN"] == "expansion"


def test_filter_by_one_or_several_types(catalog):
    assert allowed_codes(catalog, ["expansion"]) == {"ARN"}
    assert allowed_codes(catalog, ["Expansion", "core"]) == {"ARN", "LEA"}


def test_no_types_means_no_filter(catalog):
    assert allowed_codes(catalog, []) is None
    assert allowed_codes(catalog, None) is None


def test_catalog_without_types_is_an_error(tmp_path):
    old = tmp_path / "old.csv"
    old.write_text("code,name\nLEA,Alpha\n", encoding="utf-8")

    with pytest.raises(ValueError, match="no set types"):
        allowed_codes(old, ["expansion"])


def test_sets_released_after_the_date_are_left_out(catalog):
    assert allowed_codes(catalog, [], "1993-12-17") == {"LEA", "ARN"}      # that day is included
    assert allowed_codes(catalog, ["core", "expansion"], "1993-12-16") == {"LEA"}
    assert allowed_codes(catalog, ["core"], "2030-01-01") == {"LEA"}


def test_release_limit_is_read_from_the_configuration(tmp_path):
    path = tmp_path / "config.toml"
    for value, expected in (('"2026-12-23"', "2026-12-23"), ("2026-12-23", "2026-12-23"), ('""', "")):
        path.write_text(f"[scope]\nreleased_until = {value}\n", encoding="utf-8")
        assert PipelineConfig.from_toml(path).released_until == expected
    path.write_text('[scope]\nreleased_until = "23/12/2026"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="released_until"):
        PipelineConfig.from_toml(path)
