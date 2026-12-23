"""The set-type scope reaches the global validation and the static site."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1]))

import build_site  # noqa: E402
import phase3_featuremodel as phase3  # noqa: E402

ROOT = Path(__file__).parents[1]
UVL = "features\n    Card\n        optional\n            Foil\n"


@pytest.fixture
def config(tmp_path):
    cards = tmp_path / "cards"
    cards.mkdir()
    for name in ("0001-LEA-Alpha", "0002-ARN-Arabian Nights", "0003-PLG-Promo"):
        (cards / f"{name}.csv").write_text("name\nx\n", encoding="utf-8")
    catalog = tmp_path / "all_expansions.csv"
    catalog.write_text("code,name,type\nLEA,Alpha,core\nARN,Arabian Nights,expansion\nPLG,Promo,promo\n", encoding="utf-8")
    return SimpleNamespace(
        products_dir=cards, expansions_file=catalog, set_types=("core", "expansion"), reports_dir=tmp_path / "reports",
        comprehensive_rules_path=ROOT / "mtg_variability/data/MagicCompRules 20261106.txt",
    )


@pytest.mark.parametrize(("set_types", "expected"), [
    (None, {"ARN", "LEA"}),              # [scope] of the configuration
    (["core"], {"LEA"}),                 # the command line wins
    ([], {"ARN", "LEA", "PLG"}),         # no filter
])
def test_global_model_is_validated_only_with_sets_in_scope(config, tmp_path, monkeypatch, set_types, expected):
    read = []
    monkeypatch.setattr("mtg_variability.feature_model.validation.read_cards",
                        lambda path: read.append(path.name.split("-")[1]) or [])
    monkeypatch.setattr("mtg_variability.feature_model.validation.check_coverage",
                        lambda model, cards, classifier: SimpleNamespace(accepted=0, total=0, rejected_examples=[]))
    model = tmp_path / "ALL_EXPANSIONS.uvl"
    model.write_text(UVL, encoding="utf-8")

    assert phase3.validate_outputs(config, [model], set_types=set_types)
    assert set(read) == expected


def test_site_drops_trees_of_models_that_no_longer_exist(tmp_path, monkeypatch):
    analysis, models, site = tmp_path / "analysis", tmp_path / "models", tmp_path / "docs"
    analysis.mkdir()
    models.mkdir()
    for name in ("summary", "chart_descriptions"):
        (analysis / f"{name}.json").write_text(json.dumps({}), encoding="utf-8")
    for name in ("expansions", "top_level_space", "variation_points", "variation_point_evolution",
                 "feature_first_seen", "data_dictionary"):
        (analysis / f"{name}.csv").write_text("a\n", encoding="utf-8")
    for stem in ("0001-LEA", "0003-PLG"):
        (models / f"{stem}.uvl").write_text(UVL, encoding="utf-8")
    monkeypatch.setattr(build_site.PipelineConfig, "from_toml",
                        lambda path: SimpleNamespace(analysis_dir=analysis, uvl_output_dir=models))
    trees = site / "data" / "trees"

    build_site.main(["--output", str(site)])
    assert {p.name for p in trees.iterdir()} == {"0001-LEA.js", "0003-PLG.js"}

    (models / "0003-PLG.uvl").unlink()
    build_site.main(["--output", str(site)])
    assert {p.name for p in trees.iterdir()} == {"0001-LEA.js"}
    assert (site / "index.html").is_file()
