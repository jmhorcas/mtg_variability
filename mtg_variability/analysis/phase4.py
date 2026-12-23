"""Phase 4: generate every dataset needed to study MTG's variability.

All outputs are CSV files in ``analysis_dir`` (rows in expansion order) with
self-explanatory column names; ``data_dictionary.csv`` explains every column.
Configuration-space sizes are written as **exact integers** plus a readable
``a x 10^b`` form and their ``log10``.

* ``expansions.csv``                one row per expansion
* ``top_level_space.csv``           space per top-level variation point and expansion
* ``variation_points.csv``          every variation point of the global model
* ``variation_point_evolution.csv`` observed configurations per point, expansion by expansion
* ``feature_first_seen.csv``        first expansion using each feature
* ``cards.csv``                     (optional) one row per card
* ``summary.json``, ``chart_descriptions.json``, ``data_dictionary.csv``
"""

from __future__ import annotations

import csv
import json
import logging
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from flamapy.metamodels.fm_metamodel.transformations import UVLReader

from mtg_variability.analysis import dictionary
from mtg_variability.analysis.counting import ConfigurationCounter
from mtg_variability.analysis.formatting import log10_int, log10_percent, percent_sci, sci
from mtg_variability.analysis.observed import ObservedSpace
from mtg_variability.analysis.points import collect_points
from mtg_variability.analysis.z3_count import z3_count
from mtg_variability.config import PipelineConfig
from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.merging import merge_specifications
from mtg_variability.feature_model.settings import FeatureModelSettings
from mtg_variability.feature_model.specification_loader import SpecificationLoader
from mtg_variability.feature_model.validation import read_cards
from mtg_variability.rules import ComprehensiveRules
from mtg_variability.utils.expansion_files import split_stem
from mtg_variability.utils.reporting import TimingReport
from mtg_variability.utils.set_types import allowed_codes
from mtg_variability.variability.text_rules import TextRuleClassifier

logger = logging.getLogger(__name__)

GLOBAL_STEM = "ALL_EXPANSIONS"


@dataclass
class Phase4Options:
    card_level: bool = False
    limit: int | None = None
    cumulative_step: int = 1      # build the cumulative model every N expansions (0 = never)
    z3_limit: int = 2000          # count points with the Z3 plugin up to this size (0 = never)
    set_types: tuple[str, ...] | None = None   # None: [scope] set_types of config.toml
    report: TimingReport = field(default_factory=TimingReport)


def _depth(feature, level: int = 1) -> int:
    children = feature.get_children()
    return level if not children else max(_depth(c, level + 1) for c in children)


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _quantile(values: list[int], q: float) -> float:
    ordered = sorted(values)
    return float(ordered[min(len(ordered) - 1, int(q * len(ordered)))]) if ordered else 0.0


def _year(date: str) -> int | str:
    return int(date[:4]) if date[:4].isdigit() else ""


def _write_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _space_fields(prefix: str, value: int) -> dict[str, Any]:
    return {
        prefix: value,
        f"{prefix}_sci": sci(value),
        f"{prefix}_log10": round(log10_int(value), 3),
    }


def run_phase4(config_path: str | Path = "config.toml", options: Phase4Options | None = None) -> Path:
    options = options or Phase4Options()
    report = options.report
    config = PipelineConfig.from_toml(config_path)
    config.configure_logging()
    out = config.analysis_dir
    out.mkdir(parents=True, exist_ok=True)

    models = sorted(p for p in config.uvl_output_dir.glob("*.uvl") if p.stem != GLOBAL_STEM)
    allowed = allowed_codes(
        config.expansions_file, config.set_types if options.set_types is None else options.set_types
    )
    if allowed is not None:
        models = [p for p in models if split_stem(p.stem)[1].upper() in allowed]
    if options.limit:
        models = models[: options.limit]
    if not models:
        raise FileNotFoundError(f"No models found in {config.uvl_output_dir}")

    rules = ComprehensiveRules.from_file(config.comprehensive_rules_path)
    classifier = TextRuleClassifier(rules.keyword_abilities(), rules.keyword_actions())
    with report.measure("phase4", GLOBAL_STEM, "read_model"):
        global_model = UVLReader(str(config.uvl_output_dir / f"{GLOBAL_STEM}.uvl")).transform()
    with report.measure("phase4", GLOBAL_STEM, "count_space"):
        global_counter = ConfigurationCounter(global_model)
        global_space = global_counter.count()
    points = collect_points(global_model)
    observed_space = ObservedSpace(global_model, classifier, points)

    point_space = {p.path: global_counter.count_by_name(p.name) for p in points}
    z3_counts: dict[str, int | None] = {}
    if options.z3_limit:
        with report.measure("phase4", GLOBAL_STEM, "z3_count_points", limit=options.z3_limit):
            for p in points:
                z3_counts[p.path] = z3_count(global_model, p.name, point_space[p.path], options.z3_limit)

    catalog = _read_csv(config.expansions_file)
    names = {r["code"]: r["name"] for r in catalog}
    dates = {r["code"]: r.get("release_date", "") for r in catalog}
    validation = {r["expansion_code"]: r for r in _read_csv(config.reports_dir / "phase3_validation.csv")
                  if r.get("against") in ("", r["expansion_code"], None)}

    template = UVLReader(str(config.uvl_template_path)).transform()
    settings = FeatureModelSettings.from_report(config)     # same scope as the Phase 3 models
    cumulative_builder = FeatureModelBuilder(
        template, strip=("doc", "rule"),
        included_categories=settings.included_categories, exclude_features=settings.exclude_features,
    )
    loader = SpecificationLoader(config.variability_dir)
    merged_spec: dict[str, Any] | None = None
    seen_configs: set[str] = set()
    seen_oracle: set[str] = set()
    seen_model_features: set[str] = set()
    seen_point_sigs: dict[int, set[int]] = {}
    point_total_cards: dict[int, int] = {}
    point_total_features: dict[int, int] = {}
    first_seen: dict[str, tuple[int, str, str]] = {}
    rows: list[dict[str, Any]] = []
    top_rows: list[dict[str, Any]] = []
    evolution_rows: list[dict[str, Any]] = []
    card_rows: list[dict[str, Any]] = []
    total_cards = 0

    for path in models:
        index, code = split_stem(path.stem)
        index = index or len(rows) + 1
        csv_files = sorted(config.products_dir.glob(f"{index:04d}-{code}-*.csv")) or sorted(
            config.products_dir.glob(f"*-{code}-*.csv")
        )
        if not csv_files:
            logger.warning("No CSV for %s; skipping.", code)
            continue
        date = dates.get(code, "")
        year = _year(date)

        with report.measure("phase4", code, "read_model"):
            model = UVLReader(str(path)).transform()
        with report.measure("phase4", code, "count_space"):
            counter = ConfigurationCounter(model)
            model_space = counter.count()
            contributions = counter.contributions()
        with report.measure("phase4", code, "observe_cards"):
            observation = observed_space.observe(read_cards(csv_files[0]))

        measures = observation.measures
        total_cards += len(measures)
        distinct = observation.distinct_configs
        new_configs = set(observation.multiplicity) - seen_configs
        seen_configs |= set(observation.multiplicity)
        oracle = {m.name for m in measures}
        new_oracle = oracle - seen_oracle
        seen_oracle |= oracle

        feature_names = {f.name for f in model.get_features()}
        new_features = feature_names - seen_model_features
        seen_model_features |= feature_names
        for feature in sorted(observation.used_features):
            first_seen.setdefault(feature, (index, code, date))

        top = max(observation.multiplicity.items(), key=lambda kv: kv[1]) if distinct else ("", 0)
        sizes = [m.size for m in measures]
        features = model.get_features()
        concrete = sum(1 for f in features if not f.is_abstract)
        mean = lambda values: round(statistics.fmean(values), 3) if values else 0  # noqa: E731
        check = validation.get(code)

        row = {
            "expansion_order": index, "expansion_code": code, "expansion_name": names.get(code, ""),
            "release_date": date, "release_year": year,
            "cards_in_expansion": len(measures), "distinct_card_names": len(oracle),
            "new_card_names": len(new_oracle), "distinct_configurations_observed": distinct,
            "new_configurations": len(new_configs), "cumulative_distinct_configurations": len(seen_configs),
            "indistinguishable_cards_pct": round(100 * (1 - distinct / len(measures)), 2) if measures else 0,
            "most_repeated_configuration_count": top[1],
            "most_repeated_configuration_example": observation.example.get(top[0], ""),
            "mean_features_per_card": mean(sizes),
            "median_features_per_card": statistics.median(sizes) if sizes else 0,
            "p90_features_per_card": _quantile(sizes, 0.9),
            "mean_text_features_per_card": mean([m.text_size for m in measures]),
            "mean_abilities_per_card": mean([m.abilities for m in measures]),
            "mean_keywords_per_card": mean([m.keywords for m in measures]),
            "model_features": len(features),
            "model_abstract_features": sum(1 for f in features if f.is_abstract),
            "model_numeric_features": sum(1 for f in features if f.is_numerical()),
            "model_constraints": len(model.get_constraints()), "model_depth": _depth(model.root),
            "new_model_features": len(new_features), "cumulative_model_features": len(seen_model_features),
            **_space_fields("model_space", model_space),
            "observed_pct_of_model_space": percent_sci(distinct, model_space),
            "model_features_used_pct": round(
                100 * len(observation.used_features & feature_names) / max(1, concrete), 2),
            "cards_accepted_by_model_pct": (
                round(100 * int(check["cards_accepted"]) / max(1, int(check["cards_checked"])), 2) if check else ""),
            "model_satisfiable_z3": check["model_satisfiable"] if check else "",
        }

        if options.cumulative_step:
            current = loader.load_expansion(code)
            merged_spec = current if merged_spec is None else merge_specifications([merged_spec, current])
            if len(rows) % options.cumulative_step == 0 or path == models[-1]:
                with report.measure("phase4", code, "cumulative_model"):
                    cumulative_space = ConfigurationCounter(cumulative_builder.build(merged_spec)).count()
                row.update(_space_fields("cumulative_model_space", cumulative_space))
                row["cumulative_observed_pct_of_model_space"] = percent_sci(len(seen_configs), cumulative_space)
        rows.append(row)

        total = sum(log10_int(v) for v in contributions.values()) or 1.0
        for point_name, value in contributions.items():
            top_rows.append({
                "expansion_order": index, "expansion_code": code, "release_year": year,
                "variation_point": point_name, "model_space": value,
                "model_space_log10": round(log10_int(value), 3),
                "share_of_total_log10": round(log10_int(value) / total, 4),
            })

        for point_index, point in enumerate(points):
            signatures = observation.point_signatures.get(point_index, set())
            seen = seen_point_sigs.setdefault(point_index, set())
            seen |= signatures
            point_total_cards[point_index] = point_total_cards.get(point_index, 0) + observation.point_cards[point_index]
            point_total_features[point_index] = point_total_features.get(point_index, 0) + observation.point_features[point_index]
            own = counter.count_by_name(point.name)
            evolution_rows.append({
                "expansion_order": index, "expansion_code": code, "release_year": year,
                "variation_point": point.path, "cards_using_point": observation.point_cards[point_index],
                "observed_distinct_in_expansion": len(signatures),
                "cumulative_observed_distinct": len(seen),
                "model_space_log10": round(log10_int(own), 3) if own else "",
            })

        if options.card_level:
            card_rows.extend(
                {"expansion_order": index, "expansion_code": code, "card_name": m.name,
                 "configuration_id": m.config_id, "features_selected": m.size,
                 "text_features_selected": m.text_size, "abilities": m.abilities, "keywords": m.keywords}
                for m in measures
            )
        logger.info("%s: %d cards, %d distinct configs, model space %s", code, len(measures), distinct, sci(model_space))

    point_rows = []
    for point_index, point in enumerate(points):
        space = point_space[point.path]
        used = point_total_cards.get(point_index, 0)
        observed = len(seen_point_sigs.get(point_index, ()))
        z3 = z3_counts.get(point.path)
        point_rows.append({
            "variation_point": point.path, "depth": point.depth, "group_kind": point.kind,
            "concrete_features": point.concrete_features, **_space_fields("model_space", space),
            "model_space_with_constraints_z3": "" if z3 is None else z3,
            "z3_matches_structural": "" if z3 is None else z3 == space,
            "observed_distinct_configurations": observed,
            "observed_pct_of_model_space": percent_sci(observed, space),
            "cards_using_point": used,
            "cards_using_point_pct": round(100 * used / max(1, total_cards), 2),
            "mean_features_when_used": round(point_total_features.get(point_index, 0) / used, 2) if used else 0,
        })

    _write_csv(out / "expansions.csv", [c for c, _ in dictionary.EXPANSION_COLUMNS], rows)
    _write_csv(out / "top_level_space.csv", [c for c, _ in dictionary.TOP_LEVEL_COLUMNS], top_rows)
    _write_csv(out / "variation_points.csv", [c for c, _ in dictionary.VARIATION_POINT_COLUMNS], point_rows)
    _write_csv(out / "variation_point_evolution.csv", [c for c, _ in dictionary.POINT_EVOLUTION_COLUMNS], evolution_rows)
    _write_csv(
        out / "feature_first_seen.csv", [c for c, _ in dictionary.FIRST_SEEN_COLUMNS],
        [{"feature": f, "first_expansion_order": i, "first_expansion_code": c,
          "first_release_date": d, "first_release_year": _year(d)}
         for f, (i, c, d) in sorted(first_seen.items(), key=lambda kv: (kv[1][0], kv[0]))],
    )
    if options.card_level and card_rows:
        _write_csv(out / "cards.csv", list(card_rows[0]), card_rows)
    _write_csv(out / "data_dictionary.csv", ["file", "column", "description"],
               [{"file": f, "column": c, "description": d} for f, cols in dictionary.FILES.items() for c, d in cols])
    (out / "chart_descriptions.json").write_text(
        json.dumps({k: {"title": t, "description": d} for k, (t, d) in dictionary.CHARTS.items()}, indent=2), encoding="utf-8")

    observed_total = len(seen_configs)
    summary = {
        "expansions": len(rows), "cards": total_cards,
        "distinct_card_names": len(seen_oracle),
        "distinct_configurations_observed": observed_total,
        "indistinguishable_cards_pct": round(100 * (1 - observed_total / total_cards), 2) if total_cards else 0,
        "global_model_space": str(global_space),
        "global_model_space_sci": sci(global_space),
        "global_model_space_log10": round(log10_int(global_space), 3),
        "observed_pct_of_global_model_space": percent_sci(observed_total, global_space),
        "observed_pct_log10": round(log10_percent(observed_total, global_space), 3),
        "global_model_features": len(global_model.get_features()),
        "global_model_constraints": len(global_model.get_constraints()),
        "variation_points": len(points),
        "z3_verified_points": sum(1 for r in point_rows if r["z3_matches_structural"] is True),
        "z3_mismatched_points": sum(1 for r in point_rows if r["z3_matches_structural"] is False),
        "model_space_note": "Exact number of configurations allowed by the tree structure and numeric domains; "
                            "cross-tree constraints are not applied (upper bound).",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    report.write_csv(config.reports_dir / "phase4_timings.csv")
    logger.info("Phase 4 written to %s", out)
    return out
