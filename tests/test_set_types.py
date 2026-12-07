"""Restricting Phases 2-4 to some Scryfall set types."""

import pytest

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
