"""Cards and configurations with each variant."""

from flamapy.metamodels.fm_metamodel.transformations import UVLReader

from mtg_variability.analysis.exact_counting import ExactCounter
from mtg_variability.analysis.variants import _percent, variant_points, variant_rows

MODEL = """features
    Card
        optional
            Keywords
                [1..2]
                    Flying
                    Haste
                    Scry
        mandatory
            Power
                alternative
                    Integer "Power Standard"
                    Integer "Power Outlier"
constraints
    "Power Standard" => (("Power Standard" >= 0) & ("Power Standard" <= 1))
    "Power Outlier" => (("Power Outlier" >= 9) & ("Power Outlier" <= 9))
    Haste => Flying
"""


def rows(tmp_path, cards, total):
    path = tmp_path / "m.uvl"
    path.write_text(MODEL)
    model = UVLReader(str(path)).transform()
    points = variant_points(model)
    return points, variant_rows(points, model, ExactCounter(model), cards, total)


def test_a_value_split_in_two_ranges_has_no_variants(tmp_path):
    assert rows(tmp_path, {}, 0)[0] == {"Keywords": "Keywords"}


def test_variants_are_ordered_by_cards_and_compared_with_the_model(tmp_path):
    found = rows(tmp_path, {"Keywords": 40, "Scry": 30, "Flying": 20}, 100)[1]
    assert [(r["variant"], r["rank"], r["cards"]) for r in found] == [("Scry", 1, 30), ("Flying", 2, 20), ("Haste", 3, 0)]
    # keywords: {F} {S} {F H} {F S}, three values of power each; without keywords, three more configurations
    assert [r["model_configurations"] for r in found] == [6, 9, 3]
    scry = found[0]
    assert (scry["cards_pct"], scry["cards_pct_of_point"]) == (30, 75)
    assert (scry["model_pct"], scry["model_pct_of_point"], scry["cards_to_model_ratio"]) == (40, 50, 1.5)


def test_a_point_that_no_card_uses_has_no_share(tmp_path):
    assert {r["cards_pct_of_point"] for r in rows(tmp_path, {}, 0)[1]} == {0}


def test_an_almost_complete_share_is_not_rounded_to_100():
    assert _percent(10**9 - 1, 10**9) == 99.9999999
    assert _percent(10**60 - 1, 10**60) < 100 == _percent(7, 7)
    assert (_percent(1, 3), _percent(2, 3), _percent(3, 4)) == (33.333, 66.667, 75)
