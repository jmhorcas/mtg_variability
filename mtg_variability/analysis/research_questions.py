"""Research questions of the study: which charts answer them and what they show.

Single source of truth for the figures (``phase4_plots.py``) and the web app
(``build_site.py``), so both are organised as the evaluation of the article. The
findings are sentences computed from the Phase 4 files: they change with the data.
"""

from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

Row = dict[str, str]

FILES = {
    "expansions": "expansions.csv",
    "topLevel": "top_level_space.csv",
    "points": "variation_points.csv",
    "maxima": "cardinality_maxima.csv",
    "pointEvolution": "variation_point_evolution.csv",
    "configurationFrequency": "configuration_frequency.csv",
    "configurationSize": "configuration_size.csv",
    "featureUsage": "feature_usage.csv",
    "variants": "variant_distribution.csv",
    "variantsBySet": "variant_distribution_by_expansion.csv",
    "featuresByPoint": "features_by_point.csv",
    "analyzability": "analyzability.csv",
    "enumeration": "enumeration.csv",
}

GLOBAL_NAME = "ALL_EXPANSIONS"

# (column of analyzability.csv, readable name), in the order of the charts
ANALYSES = (
    ("read_seconds", "Read the UVL file"),
    ("translate_seconds", "Translate to Z3"),
    ("count_seconds", "Count configurations"),
    ("satisfiable_seconds", "Satisfiability"),
    ("card_seconds", "Check one card"),
    ("false_optional_seconds", "False-optional features"),
    ("core_dead_seconds", "Core and dead features"),
)

# Points of the chart of RQ3 about single variation points
EVOLUTION_POINTS = (
    "Text Rules > Activated Abilities", "Text Rules > Triggered Abilities", "Type Line > Creature subtypes",
    "Text Rules > Spell Abilities", "Text Rules > Keyword Abilities", "Mana Cost",
)

# Points of the figure of RQ2 about variants (the web app shows all of them)
KEYWORDS_POINT = "Text Rules > Keyword Abilities"
VARIANT_POINTS = (
    "Type Line > Card Types", "Type Line > Creature subtypes", KEYWORDS_POINT,
    "Text Rules > Triggered Abilities > Trigger Condition", "Text Rules > Triggered Abilities > Triggered Effect",
    "Text Rules > Spell Abilities > Spell Effect",
)

# Upper limits of the bins of the share of cards that use a feature (percent)
USAGE_BINS = ((0.01, "under 0.01%"), (0.1, "0.01 to 0.1%"), (1, "0.1 to 1%"), (10, "1 to 10%"), (100, "over 10%"))


@dataclass(frozen=True)
class ResearchQuestion:
    """One research question with the keys of its charts (see ``dictionary.CHARTS``)."""

    id: str
    title: str
    question: str
    charts: tuple[str, ...]
    missing: str = ""        # how to obtain the data when it does not exist


# Same wording as the introduction of the article.
RESEARCH_QUESTIONS = (
    ResearchQuestion(
        "RQ1", "Complexity",
        "How large and structurally complex is the modeled variability space of MTG cards, and which variation "
        "points primarily drive this complexity?",
        ("top_level_space", "nested_point_space", "features_by_point", "model_size_vs_space"),
    ),
    ResearchQuestion(
        "RQ2", "Realization",
        "What proportion of the modeled configuration space is realized by published cards, and how are realized "
        "configurations distributed across the modeled variability space?",
        ("point_space", "configuration_frequency", "configuration_size", "feature_usage",
         "variant_distribution", "duplicates"),
    ),
    ResearchQuestion(
        "RQ3", "Evolution",
        "How do the modeled variability space, realized configurations, and per-card structural complexity evolve "
        "across expansions?",
        ("space_vs_observed", "coverage", "model_growth", "cumulative_configurations", "new_configurations",
         "card_complexity", "point_evolution"),
    ),
    ResearchQuestion(
        "RQ4", "Analyzability",
        "To what extent can state-of-the-art automated analysis handle the resulting variability models, and what "
        "scalability limitations arise?",
        ("analysis_times", "analysis_scaling", "enumeration_scaling"),
        missing="python phase4_analyzability.py",
    ),
    ResearchQuestion(
        "RQ5", "Generality",
        "To what extent do the findings for core and expansion sets hold when the analysis is extended to the "
        "complete catalog of MTG sets, including supplemental products?",
        ("scope_space", "scope_growth", "set_type_complexity"),
        missing="python main.py --config config_all_sets.toml --phases 2 3 4",
    ),
)


def read_csv(path: Path) -> list[Row]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def load_analysis(folder: Path | None) -> dict[str, Any] | None:
    """Every Phase 4 file of a folder (``None`` if Phase 4 was not run there)."""
    if folder is None or not (Path(folder) / "summary.json").is_file():
        return None
    data: dict[str, Any] = {key: read_csv(Path(folder) / name) for key, name in FILES.items()}
    data["summary"] = json.loads((Path(folder) / "summary.json").read_text(encoding="utf-8"))
    return data


def available(question: ResearchQuestion, main: dict[str, Any], other: dict[str, Any] | None) -> bool:
    """Whether the data of the question exist."""
    if question.id == "RQ4":
        return bool(main["analyzability"] and main["enumeration"])
    if question.id == "RQ5":
        return other is not None
    return True


# ---------------------------------------------------------------- derived data


def global_space_by_point(data: dict[str, Any]) -> list[tuple[str, float]]:
    """(top-level point, log10 of its configurations), largest first."""
    top = [(r["variation_point"], float(r["model_space_log10"])) for r in data["points"] if r["depth"] == "1"]
    return sorted(top, key=lambda item: -item[1])


def analysis_times(data: dict[str, Any]) -> list[tuple[str, float, ...]]:
    """(analysis, seconds in the median set, in the slowest set and in the global model)."""
    sets = [r for r in data["analyzability"] if r["expansion_code"] != GLOBAL_NAME]
    whole = [r for r in data["analyzability"] if r["expansion_code"] == GLOBAL_NAME]
    rows = []
    for column, name in ANALYSES:
        values = [float(r[column]) for r in sets if r[column]]
        if values:
            rows.append((name, statistics.median(values), max(values), *(float(r[column]) for r in whole if r[column])))
    return rows


def usage_histogram(data: dict[str, Any]) -> list[tuple[str, int]]:
    """Features of the global model by the share of cards that use them."""
    counts = [0] * len(USAGE_BINS)
    for row in data["featureUsage"]:
        share = float(row["cards_using_feature_pct"])
        counts[next(i for i, (limit, _) in enumerate(USAGE_BINS) if share < limit or limit == 100)] += 1
    return [(label, count) for (_, label), count in zip(USAGE_BINS, counts)]


def variants_of(data: dict[str, Any], point: str) -> list[Row]:
    """Variants of a point in the global model, the most used first."""
    return [r for r in data["variants"] if r["variation_point"] == point]


def variants_covering(rows: list[Row], share: float) -> int:
    """How many of the most used variants add up to ``share`` of the uses of a point."""
    pending = share * sum(int(r["cards"]) for r in rows)
    for number, row in enumerate(rows, start=1):
        pending -= int(row["cards"])
        if pending <= 0:
            return number
    return len(rows)


def complexity_by_set_type(data: dict[str, Any], min_sets: int = 3) -> list[dict[str, Any]]:
    """Mean features per card (weighted by cards) of each set type, largest first."""
    groups: dict[str, list[Row]] = defaultdict(list)
    for row in data["expansions"]:
        if row["set_type"] and int(row["cards_in_expansion"]):
            groups[row["set_type"]].append(row)
    rows = [
        {"set_type": name, "sets": len(rows), "cards": sum(int(r["cards_in_expansion"]) for r in rows),
         "mean_features_per_card": round(weighted_mean(rows, "mean_features_per_card"), 2)}
        for name, rows in groups.items() if len(rows) >= min_sets
    ]
    return sorted(rows, key=lambda r: -r["mean_features_per_card"])


def weighted_mean(rows: list[Row], column: str) -> float:
    """Mean over the cards of several expansions."""
    cards = sum(int(r["cards_in_expansion"]) for r in rows)
    return sum(float(r[column]) * int(r["cards_in_expansion"]) for r in rows) / cards if cards else 0.0


def comparable_complexity(main: dict[str, Any], other: dict[str, Any]) -> tuple[float, float]:
    """Mean features per card of the main sets and of the complete catalog.

    Both come from ``other``: each study encodes the cards in its own global model, whose
    groups differ, so the means of two studies cannot be compared.
    """
    types = main["summary"]["set_types"]
    same = [r for r in other["expansions"] if not types or r["set_type"] in types]
    return weighted_mean(same, "mean_features_per_card"), weighted_mean(other["expansions"], "mean_features_per_card")


def scope_table(main: dict[str, Any], other: dict[str, Any]) -> list[dict[str, str]]:
    """Main figures of both studies side by side."""
    def column(data: dict[str, Any], mean: float) -> list[str]:
        s, share = data["summary"], text_rules_share(data)
        return [
            f"{s['expansions']:,}", f"{s['distinct_card_names']:,}", f"{s['distinct_configurations_observed']:,}",
            f"{s['global_model_features']:,}", f"{s['global_model_constraints']:,}", s["global_model_space_sci"],
            f"{share:.0f}%", s["observed_pct_of_global_model_space"],
            f"{mean:.2f}",
        ]

    labels = (
        "Sets", "Different cards", "Realized configurations", "Features of the global model",
        "Constraints of the global model", "Modeled space", "Share of the exponents due to rules text",
        "Realized share of the modeled space", "Mean features per card (encoded in the complete model)",
    )
    means = comparable_complexity(main, other)
    return [{"measure": m, "main": a, "all": b} for m, a, b in zip(labels, column(main, means[0]), column(other, means[1]))]


def corpus_table(main: dict[str, Any], other: dict[str, Any] | None) -> dict[str, Any]:
    """Cards and feature models of each study: what the answers are based on."""
    def column(data: dict[str, Any]) -> list[list[str]]:
        s, sets = data["summary"], [r for r in data["expansions"] if int(r["cards_in_expansion"])]

        def usual(key: str, shown: str) -> str:
            """Median of the sets, and the smallest and largest one."""
            ordered = sorted(sets, key=lambda r: float(r[key]))
            first, middle, last = (ordered[i][shown] for i in (0, (len(ordered) - 1) // 2, -1))
            return f"{middle} ({first} to {last})".replace(" x 10^0", "")

        return [
            [f"{s['expansions']:,}", f"{s['cards']:,}", f"{s['distinct_card_names']:,}",
             f"{s['distinct_configurations_observed']:,}"],
            [usual("model_features", "model_features"), usual("model_constraints", "model_constraints"),
             usual("model_space_log10", "model_space_sci")],
            [f"{s['global_model_features']:,}", f"{s['global_model_integer_features']:,}",
             f"{s['global_model_constraints']:,}", s["global_model_space_sci"]],
        ]

    groups = (
        ("Cards", ("Sets", "Published cards, counting reprints", "Different cards", "Different configurations")),
        ("Feature model of a set: median (smallest to largest)", ("Features", "Constraints", "Configurations")),
        ("Global feature model", ("Features", "Of them, Integer", "Constraints", "Configurations")),
    )
    columns = [column(data) for data in (main, other) if data is not None]
    note = (
        "Published cards count every printing of a card, in the same set or in others. Different cards count each name "
        "once. Cards that the model cannot tell apart share one configuration."
    )
    if other is not None:
        extra = other["summary"]["distinct_card_names"] - main["summary"]["distinct_card_names"]
        note += (
            f" The research questions are answered with the core and expansion sets. The other {extra:,} different cards "
            "were only published in other products (Commander decks, Masters sets, humorous sets...), and are studied in RQ5."
        )
        empty = sum(1 for r in other["expansions"] if not int(r["cards_in_expansion"]))
        if empty:
            note += (
                f" {empty} sets of the catalog have no cards, only tokens and similar objects, so their models are not in "
                "the medians and ranges."
            )
    return {
        "head": ["", "core and expansion sets", "complete catalog"][:len(columns) + 1],
        "groups": [
            {"title": title, "rows": [[name, *(c[g][i] for c in columns)] for i, name in enumerate(names)]}
            for g, (title, names) in enumerate(groups)
        ],
        "note": note,
    }


def text_rules_share(data: dict[str, Any]) -> float:
    points = dict(global_space_by_point(data))
    return 100 * points.get("Text Rules", 0.0) / (sum(points.values()) or 1.0)


# ---------------------------------------------------------------- findings


def findings(main: dict[str, Any], other: dict[str, Any] | None = None) -> dict[str, list[str]]:
    """Answers in brief: a few sentences per research question."""
    result = {"RQ1": _complexity(main), "RQ2": _realization(main), "RQ3": _evolution(main)}
    if main["analyzability"]:
        result["RQ4"] = _analyzability(main)
    if other is not None:
        result["RQ5"] = _generality(main, other)
    return result


def _complexity(data: dict[str, Any]) -> list[str]:
    s, top = data["summary"], global_space_by_point(data)
    total = sum(v for _, v in top) or 1.0
    nested = [r for r in data["points"] if r["depth"] == "2" and r["variation_point"].startswith("Text Rules > ")]
    sentences = [
        f"The global model has {s['global_model_features']:,} features ({s['global_model_integer_features']} of them "
        f"numeric) and {s['global_model_constraints']} constraints, and admits exactly "
        f"{s['global_model_space_sci']} configurations.",
        f"{top[0][0]} is the main driver, with {100 * top[0][1] / total:.0f}% of the exponents of all the points, followed by "
        f"{top[1][0]} ({100 * top[1][1] / total:.0f}%) and {top[2][0]} ({100 * top[2][1] / total:.0f}%).",
    ]
    if "global_model_space_upper_bound_log10" in s:
        removed = s["global_model_space_upper_bound_log10"] - s["global_model_space_log10"]
        sentences.append(
            f"The constraints between features matter: without them the space would be {s['global_model_space_upper_bound_sci']}, "
            f"10^{removed:.0f} times larger.")
    if len(nested) > 1:
        first, second = sorted(nested, key=lambda r: -float(r["model_space_log10"]))[:2]
        sentences.append(
            f"Within the rules text, {_leaf(first)} (10^{float(first['model_space_log10']):.0f}) and "
            f"{_leaf(second)} (10^{float(second['model_space_log10']):.0f}) contribute the most.")
    return sentences


def _realization(data: dict[str, Any]) -> list[str]:
    s = data["summary"]
    configurations = s["distinct_configurations_observed"]
    single = next((int(r["configurations"]) for r in data["configurationFrequency"]
                   if r["cards_sharing_configuration"] == "1"), 0)
    usage = usage_histogram(data)
    rare = sum(count for _, count in usage[:2])
    full = [_leaf(r) for r in data["points"]
            if r["depth"] == "1" and int(r["observed_distinct_configurations"]) >= int(r["model_space"]) > 1]
    sentences = [
        f"The {s['distinct_card_names']:,} different cards realize {configurations:,} configurations: "
        f"{s['observed_pct_of_global_model_space']} of the modeled space.",
        f"{100 * single / max(1, configurations):.0f}% of the realized configurations belong to a single card.",
        f"Use is very uneven: {100 * rare / max(1, sum(c for _, c in usage)):.0f}% of the features appear in fewer than "
        "1 in 1,000 cards.",
    ]
    if full:
        sentences.append(f"The simplest points are fully realized ({', '.join(full)}).")
    keywords = variants_of(data, KEYWORDS_POINT)
    if keywords:
        def shares(row: Row) -> tuple[float, float]:
            return float(row["cards_pct_of_point"]), float(row["model_pct_of_point"])

        first, modeled = keywords[0], max(keywords, key=lambda r: float(r["model_pct_of_point"]))
        sentences.append(
            f"Cards concentrate on a few variants: {variants_covering(keywords, 0.8)} of the {len(keywords)} keyword "
            f"abilities add up to 80% of their uses. {first['variant']}, the most common, is in {shares(first)[0]:.0f}% of "
            f"the cards with keywords, but in {shares(first)[1]:.2g}% of the configurations with keywords.")
        sentences.append(
            "In the model, the variants that carry numbers weigh the most, because each value is a different "
            f"configuration: {modeled['variant']} is in {shares(modeled)[1]:.2g}% of the configurations with keywords and "
            f"in {shares(modeled)[0]:.2g}% of the cards with keywords.")
    return sentences


def _evolution(data: dict[str, Any]) -> list[str]:
    rows = [r for r in data["expansions"] if r["release_year"]]
    cumulative = [r for r in rows if r["cumulative_model_space_log10"]]
    sentences = []
    if cumulative:
        first, last = cumulative[0], cumulative[-1]
        sentences.append(
            f"From {first['release_year']} to {last['release_year']}, the cumulative model grows from "
            f"10^{float(first['cumulative_model_space_log10']):.0f} to 10^{float(last['cumulative_model_space_log10']):.0f} "
            f"configurations, and the realized ones from {int(first['cumulative_distinct_configurations']):,} to "
            f"{int(last['cumulative_distinct_configurations']):,}.")
    if rows:
        start, end = int(rows[0]["release_year"]), max(int(r["release_year"]) for r in rows)
        early = [r for r in rows if int(r["release_year"]) < start + 5]
        late = [r for r in rows if int(r["release_year"]) > end - 5]
        a, b = (weighted_mean(part, "mean_features_per_card") for part in (early, late))
        sentences.append(
            f"A card selects {a:.1f} features on average in the first five years and {b:.1f} in the last five "
            f"({100 * (b - a) / a:+.0f}%).")
        novelty = [100 * sum(int(r["new_configurations"]) for r in part)
                   / max(1, sum(int(r["distinct_configurations_observed"]) for r in part)) for part in (early, late)]
        sentences.append(
            f"In those periods, {novelty[0]:.0f}% and {novelty[1]:.0f}% of the configurations of an expansion had not "
            "appeared before.")
    return sentences


def _analyzability(data: dict[str, Any]) -> list[str]:
    sets = [r for r in data["analyzability"] if r["expansion_code"] != GLOBAL_NAME]
    whole = next((r for r in data["analyzability"] if r["expansion_code"] == GLOBAL_NAME), None)
    sentences = []
    if sets:
        slowest = max(float(r["satisfiable_seconds"]) for r in sets)
        dead = sum(int(r["dead_features"]) for r in data["analyzability"])
        sentences.append(
            f"Z3 decides the satisfiability of each of the {len(sets)} set models in at most {_seconds(slowest)}"
            + (f", and of the global model in {_seconds(float(whole['satisfiable_seconds']))}." if whole else ".")
            + (" No model has dead features." if dead == 0 else f" There are {dead} dead features in total."))
        typical = statistics.median(float(r["core_dead_seconds"]) for r in sets)
        sentences.append(
            f"Analyses that ask about every feature scale worse: core and dead features take {_seconds(typical)} in the "
            "median set" + (f" and {_seconds(float(whole['core_dead_seconds']))} in the global model." if whole else "."))
    if data["enumeration"]:
        found = sum(int(r["configurations"]) for r in data["enumeration"])
        rate = found / max(1e-9, sum(float(r["seconds"]) for r in data["enumeration"]))
        sentences.append(
            f"Enumeration is the main limitation: Z3 lists about {rate:,.0f} configurations per second, so it only counts "
            f"small variation points ({len(data['enumeration'])} of {data['summary']['variation_points']} here).")
    if whole:
        sentences.append(
            f"Our counter obtains the exact size of the whole space, with every constraint and without listing it, in "
            f"{_seconds(float(whole['count_seconds']))} for the global model.")
    return sentences


def _generality(main: dict[str, Any], other: dict[str, Any]) -> list[str]:
    a, b = main["summary"], other["summary"]
    means = comparable_complexity(main, other)
    return [
        f"Going from {a['expansions']} to {b['expansions']} sets adds "
        f"{b['distinct_card_names'] - a['distinct_card_names']:,} different cards and "
        f"{b['global_model_features'] - a['global_model_features']:,} features, and the modeled space grows from "
        f"10^{a['global_model_space_log10']:.0f} to 10^{b['global_model_space_log10']:.0f}.",
        f"Rules text provides {text_rules_share(main):.0f}% of the exponent in the main study and "
        f"{text_rules_share(other):.0f}% in the complete catalog.",
        f"The realized share goes from {a['observed_pct_of_global_model_space']} to "
        f"{b['observed_pct_of_global_model_space']}.",
        f"A card selects {means[0]:.1f} features on average in the main sets and {means[1]:.1f} in the complete catalog, "
        "with every card encoded in the same model.",
    ]


def _leaf(row: Row) -> str:
    return row["variation_point"].split(" > ")[-1]


def _seconds(value: float) -> str:
    return f"{1000 * value:.0f} ms" if value < 0.1 else f"{value:.1f} s"
