"""Build the static web app (``docs/``) that explores all feature models.

    python build_site.py            # needs Phase 3 and Phase 4 outputs
    python -m http.server -d docs   # or just open docs/index.html

The site has one section per research question of the article (``#rq1`` ... ``#rq5``),
defined in ``analysis/research_questions.py``, and an explorer of the data.
The site is fully static and offline (no CDN, no server code): data lives in
``docs/data/*.js`` and charts are plain SVG that can be exported (SVG button,
PDF through the browser print dialog).
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from flamapy.metamodels.fm_metamodel.transformations import UVLReader

from mtg_variability.analysis import research_questions as rq
from mtg_variability.analysis.dictionary import CHARTS
from mtg_variability.analysis.points import group_kind
from mtg_variability.analysis.research_questions import read_csv
from mtg_variability.config import PipelineConfig
from mtg_variability.utils.expansion_files import prune_stale, split_stem
from mtg_variability.utils.progress import tracked

ASSETS = Path(__file__).parent / "webapp"
DOC_LIMIT = 500
ATTRIBUTE_KEYS = {"gameplay": "gp", "rule": "r", "value": "v", "core_range": "cr", "observed_cardinality": "oc"}


def node(feature, group: str, with_doc: bool) -> dict:
    attributes = {a.name: a.default_value for a in feature.get_attributes()}
    item = {"n": feature.name, "g": group}
    if feature.is_abstract:
        item["a"] = 1
    if feature.is_numerical():
        item["i"] = 1
    # explicit short keys (first letters would collide: gameplay/group, core_range/children)
    for key, short in ATTRIBUTE_KEYS.items():
        if key in attributes:
            item[short] = attributes[key]
    if with_doc and "doc" in attributes:
        item["d"] = str(attributes["doc"])[:DOC_LIMIT]
    children = []
    for relation in feature.get_relations():
        kind = group_kind(relation)
        children.extend(node(child, kind, with_doc) for child in relation.children)
    if children:
        item["c"] = children
    return item


def write_js(path: Path, variable: str, payload) -> None:
    path.write_text(f"{variable} = {json.dumps(payload, separators=(',', ':'))};\n", encoding="utf-8")


VARIANT_FIELDS = ("variant", "cards", "cards_pct", "cards_pct_of_point", "model_configurations_sci", "model_pct",
                  "model_pct_of_point")


def variants_by_point(rows: list[dict]) -> dict[str, list[list]]:
    """Point -> its variants, the most used first, each with the values of ``VARIANT_FIELDS``."""
    points: dict[str, list[list]] = {}
    for r in rows:
        points.setdefault(r["variation_point"], []).append(
            [r[k] if k in ("variant", "model_configurations_sci") else float(r[k]) for k in VARIANT_FIELDS])
    return points


def write_variants(folder: Path, rows: list[dict]) -> set[str]:
    """One file per set, loaded by the page when the set is chosen."""
    sets: dict[str, list[dict]] = {}
    for r in rows:
        sets.setdefault(f"{int(r['expansion_order']):04d}-{r['expansion_code']}", []).append(r)
    for stem, own in sets.items():
        write_js(folder / f"{stem}.js", f"(window.VARIANTS=window.VARIANTS||{{}})['{stem}']", variants_by_point(own))
    return {f"{stem}.js" for stem in sets}


def site_data(main: dict, other: dict | None, dictionary: list[dict]) -> dict:
    """Everything the charts need; ``other`` is the study of the complete catalog (RQ5)."""
    findings = rq.findings(main, other)
    columns = ("expansion_order", "expansion_code", "release_year", "variation_point", "cumulative_observed_distinct")
    result = {
        **{key: main[key] for key in ("summary", "expansions", "points", "maxima", "configurationFrequency", "configurationSize",
                                      "featuresByPoint", "analyzability", "enumeration")},
        "pointEvolution": [{k: r[k] for k in columns} for r in main["pointEvolution"]],
        "variants": variants_by_point(main["variants"]),
        "topLevel": [{k: r[k] for k in ("expansion_order", "variation_point", "model_space_log10")} for r in main["topLevel"]],
        "questions": [
            {"id": q.id, "title": q.title, "question": q.question, "charts": q.charts, "missing": q.missing,
             "available": rq.available(q, main, other), "findings": findings.get(q.id, [])}
            for q in rq.RESEARCH_QUESTIONS
        ],
        "derived": {
            "spaceByPoint": rq.global_space_by_point(main), "usage": rq.usage_histogram(main),
            "analysisTimes": rq.analysis_times(main), "evolutionPoints": rq.EVOLUTION_POINTS,
        },
        "corpus": rq.corpus_table(main, other),
        "charts": {key: {"title": title, "description": text} for key, (title, text) in CHARTS.items()},
        "dictionary": dictionary,
    }
    if other is not None:
        keep = ("expansion_order", "expansion_code", "expansion_name", "release_date", "release_year",
                "cumulative_model_space_log10")
        result["comparison"] = {
            "table": rq.scope_table(main, other), "spaceByPoint": rq.global_space_by_point(other),
            "setTypes": rq.complexity_by_set_type(other),
            "expansions": [{k: r[k] for k in keep} for r in other["expansions"]],
        }
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--output", type=Path, default=Path("docs"))
    parser.add_argument("--no-trees", action="store_true", help="Skip per-expansion trees (smaller site).")
    args = parser.parse_args(argv)

    config = PipelineConfig.from_toml(args.config)
    site, data = args.output, args.output / "data"
    (data / "trees").mkdir(parents=True, exist_ok=True)
    (data / "variants").mkdir(exist_ok=True)
    for asset in ASSETS.iterdir():
        shutil.copy(asset, site / asset.name)

    main_data = rq.load_analysis(config.analysis_dir)
    if main_data is None or not main_data["variants"]:
        raise SystemExit(f"No up-to-date results in {config.analysis_dir}: run Phase 4 first.")
    other = rq.load_analysis(config.comparison_analysis_dir)
    write_js(data / "overview.js", "window.MTG", site_data(main_data, other, read_csv(config.analysis_dir / "data_dictionary.csv")))
    for question in rq.RESEARCH_QUESTIONS:
        if not rq.available(question, main_data, other):
            print(f"{question.id} has no data yet. Run first: {question.missing}")

    prune_stale(data / "variants", "js", write_variants(data / "variants", main_data["variantsBySet"]))
    written: set[str] = set()
    if not args.no_trees:
        for path in tracked(sorted(config.uvl_output_dir.glob("*.uvl")), "feature trees written", print):
            model = UVLReader(str(path)).transform()
            is_global = split_stem(path.stem)[1] == "ALL_EXPANSIONS"
            tree = {
                "stem": path.stem,
                "tree": node(model.root, "root", with_doc=is_global),
                "constraints": [c.ast.pretty_str() for c in model.get_constraints()],
            }
            write_js(data / "trees" / f"{path.stem}.js", f"(window.TREES=window.TREES||{{}})['{path.stem}']", tree)
            written.add(f"{path.stem}.js")
    removed = prune_stale(data / "trees", "js", written)
    if removed:
        print(f"Removed {len(removed)} trees of models that no longer exist")

    print(f"Site written to {site} (open {site / 'index.html'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
