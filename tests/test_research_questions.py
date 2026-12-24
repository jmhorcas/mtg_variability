"""The figures and the web site are organised by the research questions of the article."""

import json
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

import build_site  # noqa: E402
import phase4_plots  # noqa: E402
from mtg_variability.analysis import research_questions as rq  # noqa: E402
from mtg_variability.analysis.dictionary import CHARTS  # noqa: E402
from mtg_variability.analysis.phase4 import frequency_rows  # noqa: E402

KEYS = [key for question in rq.RESEARCH_QUESTIONS for key in question.charts]


def expansion(order, code, set_type, year, cards, mean, space):
    return {
        "expansion_order": str(order), "expansion_code": code, "expansion_name": code.title(), "set_type": set_type,
        "release_date": f"{year}-03-01", "release_year": str(year), "cards_in_expansion": str(cards),
        "new_card_names": str(cards), "distinct_configurations_observed": str(cards), "new_configurations": str(cards),
        "new_configurations_pct": "100", "indistinguishable_cards_pct": "0", "mean_features_per_card": str(mean),
        "p90_features_per_card": "30", "mean_abilities_per_card": "1.5", "model_features": "200",
        "model_constraints": str(order), "model_space_sci": f"1 x 10^{space}", "model_space_log10": str(space), "cumulative_model_space_log10": str(space),
        "cumulative_model_features": "200", "cumulative_distinct_configurations": str(cards * order),
    }


def point(path, depth, space, observed):
    return {"variation_point": path, "depth": str(depth), "model_space_log10": str(space),
            "model_space": str(10 ** space), "observed_distinct_configurations": str(observed),
            "observed_pct_of_model_space": "1 x 10^0 %"}


def variant(name, cards):
    return {"variation_point": rq.KEYWORDS_POINT, "variant": name, "rank": "1", "cards": str(cards), "cards_pct": str(cards / 2),
            "cards_pct_of_point": str(cards), "model_configurations": "100", "model_configurations_sci": "100",
            "model_pct": "2", "model_pct_of_point": "2.5", "cards_to_model_ratio": "1"}


def timing(code, core):
    return {"expansion_code": code, "model_features": "200", "dead_features": "0", "core_dead_seconds": str(core)} | {
        column: str(core) if column == "core_dead_seconds" else "0.1" for column, _ in rq.ANALYSES}


@pytest.fixture
def study():
    points = [
        point("Text Rules", 1, 8, 90), point("Text Rules > Keyword Abilities", 2, 5, 40),
        point("Text Rules > Spell Abilities", 2, 3, 40), point("Type Line", 1, 2, 60), point("Colors", 1, 1, 10),
    ]
    return {
        "summary": {
            "expansions": 2, "cards": 180, "distinct_card_names": 150, "distinct_configurations_observed": 140,
            "global_model_features": 300, "global_model_integer_features": 20, "global_model_constraints": 9,
            "global_model_space_sci": "1 x 10^11", "global_model_space_log10": 11.0, "variation_points": 5,
            "observed_pct_of_global_model_space": "1.4 x 10^-7 %", "set_types": ["core"],
        },
        "expansions": [expansion(1, "LEA", "core", 1993, 50, 20, 9), expansion(2, "XYZ", "core", 2020, 100, 26, 11)],
        "topLevel": [{"expansion_order": "1", "variation_point": "Text Rules", "model_space_log10": "7"}],
        "points": points,
        "maxima": [],
        "pointEvolution": [
            {"expansion_order": str(i), "expansion_code": code, "release_year": year, "variation_point": name,
             "cumulative_observed_distinct": str(10 * i)}
            for i, code, year in ((1, "LEA", "1993"), (2, "XYZ", "2020")) for name in rq.EVOLUTION_POINTS],
        "configurationFrequency": [{"cards_sharing_configuration": "1", "configurations": "133"},
                                   {"cards_sharing_configuration": "2", "configurations": "7"}],
        "configurationSize": [{"features_selected": "20", "distinct_configurations": "140"}],
        "featureUsage": [{"cards_using_feature_pct": v} for v in ("0", "0.05", "0.5", "10", "100")],
        "variants": [variant(name, cards) for name, cards in (("Flying", 60), ("Haste", 30), ("Scry", 6), ("Ward", 4))],
        "variantsBySet": [variant("Flying", 5) | {"expansion_order": "1", "expansion_code": "LEA"}],
        "featuresByPoint": [{"variation_point": "Text Rules", "features": "10", "boolean_features": "6",
                             "integer_features": "3", "abstract_features": "1"}],
        "analyzability": [timing("LEA", 1.0), timing("XYZ", 3.0), timing(rq.GLOBAL_NAME, 60.0)],
        "enumeration": [{"variation_point": "Colors", "configurations": "10", "seconds": "0.05"}],
    }


def test_every_chart_of_a_question_is_described_plotted_and_in_the_site():
    source = (ROOT / "webapp" / "app.js").read_text(encoding="utf-8")
    in_site = set(re.findall(r"^  (\w+): (?:host|\()", source, re.M))
    assert len(KEYS) == len(set(KEYS))
    assert set(KEYS) == set(CHARTS) == in_site
    assert all(hasattr(phase4_plots.Figures, key) for key in KEYS)


def test_every_figure_can_be_drawn(study, tmp_path):
    figures = phase4_plots.Figures(tmp_path, study, study)
    for question in rq.RESEARCH_QUESTIONS:
        for key in question.charts:
            name = figures.save(getattr(figures, key)(), question.id, key)
            assert (tmp_path / f"{name}.svg").stat().st_size > 0


def test_site_data_with_and_without_the_optional_analyses(study):
    full = build_site.site_data(study, study, [])
    json.dumps(full)
    assert all(q["available"] and q["findings"] for q in full["questions"])

    basic = build_site.site_data(study | {"analyzability": [], "enumeration": []}, None, [])
    state = {q["id"]: q for q in basic["questions"]}
    assert [i for i, q in state.items() if q["available"]] == ["RQ1", "RQ2", "RQ3"]
    assert "phase4_analyzability.py" in state["RQ4"]["missing"]
    assert "config_all_sets.toml" in state["RQ5"]["missing"]
    assert "comparison" not in basic


def test_findings_use_the_numbers_of_the_study(study):
    findings = rq.findings(study, None)
    assert "Text Rules is the main driver, with 73%" in findings["RQ1"][1]
    assert findings["RQ2"][1].startswith("95% ")
    assert "20.0 features" in findings["RQ3"][1] and "26.0" in findings["RQ3"][1]


def test_usage_histogram_counts_every_feature_once(study):
    assert [count for _, count in rq.usage_histogram(study)] == [1, 1, 1, 0, 2]


def test_a_few_variants_cover_most_uses(study):
    rows = rq.variants_of(study, rq.KEYWORDS_POINT)
    assert [rq.variants_covering(rows, share) for share in (0.5, 0.8, 0.9, 0.95, 1)] == [1, 2, 2, 3, 4]
    sentence = rq.findings(study)["RQ2"][-2]
    assert "2 of the 4 keyword abilities" in sentence and "Flying" in sentence and "60%" in sentence and "2.5%" in sentence


def test_variants_of_each_set_go_to_their_own_file(study, tmp_path):
    assert build_site.write_variants(tmp_path, study["variantsBySet"]) == {"0001-LEA.js"}
    text = (tmp_path / "0001-LEA.js").read_text()
    assert json.loads(text[text.index(" = ") + 3:].rstrip(";\n")) == {
        rq.KEYWORDS_POINT: [["Flying", 5.0, 2.5, 5.0, "100", 2.0, 2.5]]}


def test_analysis_times_are_median_slowest_and_global(study):
    times = {name: values for name, *values in rq.analysis_times(study)}
    assert times[dict(rq.ANALYSES)["core_dead_seconds"]] == [2.0, 3.0, 60.0]


def test_set_type_complexity_is_weighted_by_cards(study):
    [row] = rq.complexity_by_set_type(study, min_sets=2)
    assert (row["set_type"], row["sets"], row["mean_features_per_card"]) == ("core", 2, 24.0)
    assert rq.complexity_by_set_type(study, min_sets=3) == []


def test_both_scopes_are_compared_in_the_same_model(study):
    # the main sets are encoded with more features in the model of the complete catalog
    sets = [expansion(1, "LEA", "core", 1993, 50, 22, 9), expansion(2, "XYZ", "core", 2020, 100, 28, 11),
            expansion(3, "PRO", "promo", 2021, 150, 20, 11)]
    assert rq.comparable_complexity(study, study | {"expansions": sets}) == (26.0, 23.0)


def test_frequency_rows_group_configurations_by_number_of_cards():
    rows = {r["cards_sharing_configuration"]: r["configurations"] for r in frequency_rows([1, 1, 2, 4, 60])}
    assert rows == {"1": 2, "2": 1, "3 to 5": 1, "6 to 10": 0, "11 to 50": 0, "over 50": 1}


def test_config_of_the_complete_catalog_only_changes_folders_and_scope():
    main, every = (tomllib.loads((ROOT / name).read_text(encoding="utf-8")) for name in ("config.toml", "config_all_sets.toml"))
    outputs = {"variability_dir", "reports_dir", "analysis_dir", "uvl_output_dir"}
    assert every["scope"]["set_types"] == []
    assert every["paths"]["analysis_dir"] == main["paths"].pop("comparison_analysis_dir")
    for key in outputs:
        assert every["paths"].pop(key) != main["paths"].pop(key)
    for data in (main, every):
        data.pop("scope")
        data["scryfall"].pop("contact")
    assert every == main


def test_the_table_of_cards_and_models(study):
    alone = rq.corpus_table(study, None)
    assert alone["head"] == ["", "core and expansion sets"]
    cards, sets, whole = (dict(g["rows"]) for g in alone["groups"])
    assert (cards["Published cards, counting reprints"], cards["Different cards"]) == ("180", "150")
    assert sets["Configurations"] == "1 x 10^9 (1 x 10^9 to 1 x 10^11)"
    assert whole["Features"] == "300"

    catalog = study | {"summary": study["summary"] | {"distinct_card_names": 1400}}
    both = rq.corpus_table(study, catalog)
    assert both["groups"][0]["rows"][2] == ["Different cards", "150", "1,400"]
    assert "other 1,250 different cards" in both["note"]
