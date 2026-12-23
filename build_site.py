"""Build the static web app (``docs/``) that explores all feature models.

    python build_site.py            # needs Phase 3 and Phase 4 outputs
    python -m http.server -d docs   # or just open docs/index.html

The site is fully static and offline (no CDN, no server code): data lives in
``docs/data/*.js`` and charts are plain SVG that can be exported (SVG button,
PDF through the browser print dialog).
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

from flamapy.metamodels.fm_metamodel.transformations import UVLReader

from mtg_variability.analysis.points import group_kind
from mtg_variability.config import PipelineConfig
from mtg_variability.utils.expansion_files import prune_stale, split_stem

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


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--output", type=Path, default=Path("docs"))
    parser.add_argument("--no-trees", action="store_true", help="Skip per-expansion trees (smaller site).")
    args = parser.parse_args(argv)

    config = PipelineConfig.from_toml(args.config)
    site, data = args.output, args.output / "data"
    (data / "trees").mkdir(parents=True, exist_ok=True)
    for asset in ASSETS.iterdir():
        shutil.copy(asset, site / asset.name)

    analysis = config.analysis_dir
    evolution_columns = ("expansion_order", "expansion_code", "release_year", "variation_point",
                         "cards_using_point", "observed_distinct_in_expansion",
                         "cumulative_observed_distinct", "model_space_log10")
    write_js(data / "overview.js", "window.MTG", {
        "summary": json.loads((analysis / "summary.json").read_text(encoding="utf-8")),
        "expansions": read_csv(analysis / "expansions.csv"),
        "topLevel": read_csv(analysis / "top_level_space.csv"),
        "points": read_csv(analysis / "variation_points.csv"),
        "pointEvolution": [{k: r[k] for k in evolution_columns} for r in read_csv(analysis / "variation_point_evolution.csv")],
        "firstSeen": read_csv(analysis / "feature_first_seen.csv"),
        "charts": json.loads((analysis / "chart_descriptions.json").read_text(encoding="utf-8")),
        "dictionary": read_csv(analysis / "data_dictionary.csv"),
    })

    written: set[str] = set()
    if not args.no_trees:
        for path in sorted(config.uvl_output_dir.glob("*.uvl")):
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
