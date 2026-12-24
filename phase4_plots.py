"""Draw the figures of the research questions from the Phase 4 files (SVG + PDF).

    python phase4_plots.py                       # x axis = release date
    python phase4_plots.py --x order             # x axis = Phase 1 order
    python phase4_plots.py --rq RQ1 RQ3          # only these research questions
    python phase4_plots.py --formats svg pdf png

Files are named after their research question (``rq1_top_level_space.svg``), and
``figures/captions.md`` lists them by question with the findings. The charts of
each question are defined in ``analysis/research_questions.py``, shared with the
web app. Questions whose data do not exist are skipped with a message.

Huge numbers (the modeled space has more than a hundred digits) are drawn through
their ``log10`` and labelled as powers of ten.
"""

from __future__ import annotations

import argparse
import math
import re
import textwrap
from collections.abc import Callable
from itertools import accumulate
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

from mtg_variability.analysis import research_questions as rq  # noqa: E402
from mtg_variability.analysis.dictionary import CHARTS  # noqa: E402
from mtg_variability.config import PipelineConfig  # noqa: E402
from mtg_variability.utils.progress import progress  # noqa: E402

# Colorblind-safe order (same slots as webapp/style.css); never cycled.
COLORS = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
MUTED = "#b9bfc7"


def num(row, key) -> float:
    value = row.get(key, "")
    return float(value) if value not in ("", None) else float("nan")


def fractional_year(row) -> float:
    date = row.get("release_date", "")
    if len(date) >= 7 and date[:4].isdigit():
        return int(date[:4]) + (int(date[5:7]) - 1) / 12
    year = row.get("release_year", "")
    return int(year) + 0.5 if year.isdigit() else float("nan")


class Figures:
    """One method per chart key of ``dictionary.CHARTS``."""

    def __init__(self, folder: Path, main: dict[str, Any], other: dict[str, Any] | None,
                 formats=("svg",), x_mode: str = "year", min_cards: int = 0) -> None:
        self.folder, self.main, self.other = folder, main, other
        self.formats, self.x_mode = formats, x_mode
        self.expansions = self._dated(main["expansions"])
        self.per_set = [r for r in self.expansions if float(r["cards_in_expansion"]) >= min_cards]
        self.cumulative = [r for r in self.expansions if r["cumulative_model_space_log10"]]
        plt.rcParams.update({
            "font.size": 9, "axes.grid": True, "grid.color": "#e3e6ea", "grid.linewidth": 0.8, "axes.axisbelow": True,
            "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#9aa1ab",
            "svg.fonttype": "none", "legend.frameon": False,
        })

    # -- helpers -----------------------------------------------------------
    def _dated(self, rows):
        return [r for r in rows if self.x_mode == "order" or not math.isnan(fractional_year(r))]

    def x(self, row) -> float:
        return num(row, "expansion_order") if self.x_mode == "order" else fractional_year(row)

    @property
    def x_label(self) -> str:
        return "Expansion (chronological order)" if self.x_mode == "order" else "Release date"

    def save(self, fig, question: str, key: str) -> str:
        title, text = CHARTS[key]
        width, height = fig.get_size_inches()
        lines = textwrap.wrap(text, int(width * 16))
        note = (0.12 + 0.14 * len(lines)) / height
        fig.suptitle(title, fontsize=10, fontweight="bold")
        fig.text(0.01, 0.01, "\n".join(lines), fontsize=7, va="bottom", ha="left")
        fig.tight_layout(rect=(0, note, 1, 0.98))
        name = f"{question.lower()}_{key}"
        for fmt in self.formats:
            fig.savefig(self.folder / f"{name}.{fmt}")
        plt.close(fig)
        return name

    @staticmethod
    def _powers(axis) -> None:
        axis.set_major_locator(MaxNLocator(integer=True))
        axis.set_major_formatter(FuncFormatter(lambda v, _: f"$10^{{{v:g}}}$"))

    def _time_line(self, series, ylabel, *, powers=False, scatter=False):
        """``series``: (label, rows, function row -> y)."""
        fig, ax = plt.subplots(figsize=(7, 4.4))
        for color, (label, rows, value) in zip(COLORS, series, strict=False):
            pairs = [(self.x(r), value(r)) for r in rows]
            pairs = [(x, y) for x, y in pairs if not math.isnan(y)]
            if not pairs:
                continue
            if scatter:
                ax.scatter(*zip(*pairs), s=22, color=color, edgecolors="white", linewidths=0.8, label=label)
            else:
                ax.plot(*zip(*pairs), color=color, linewidth=2, label=label)
        ax.set_xlabel(self.x_label)
        ax.set_ylabel(ylabel)
        if powers:
            self._powers(ax.yaxis)
        else:
            ax.set_ylim(bottom=0)
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        if len(series) > 1:  # above the plot, so that it never covers a line
            ax.legend(fontsize=8, loc="lower left", bbox_to_anchor=(0, 1), ncols=min(3, len(series)))
        return fig

    def _bars(self, labels, series, xlabel, *, powers=False, stacked=False, colors=COLORS, fmt=None):
        """Horizontal bars; ``series``: (label, values)."""
        size = 0.3 * len(labels) * (1 if stacked or len(series) == 1 else 1.4)
        fig, ax = plt.subplots(figsize=(7, max(3.2, size + 1.6)))
        positions = range(len(labels))
        height = 0.6 if stacked or len(series) == 1 else 0.8 / len(series)
        left = [0.0] * len(labels)
        for i, (label, values) in enumerate(series):
            offset = 0 if stacked or len(series) == 1 else (i - (len(series) - 1) / 2) * height
            color = colors if not isinstance(colors, tuple) else colors[i]
            bars = ax.barh([p + offset for p in positions], values, height=height, left=left if stacked else None,
                           color=color, edgecolor="white", linewidth=1, label=label)
            if stacked:
                left = [a + b for a, b in zip(left, values, strict=True)]
            elif fmt:
                ax.bar_label(bars, labels=[fmt(v) for v in values], fontsize=7, padding=2)
        ax.set_yticks(list(positions), labels, fontsize=8 if len(labels) < 25 else 6.5)
        ax.invert_yaxis()
        ax.grid(axis="y", visible=False)
        ax.set_xlabel(xlabel)
        if powers:
            self._powers(ax.xaxis)
        if len(series) > 1:
            ax.legend(fontsize=8, loc="lower right")
        return fig

    @staticmethod
    def _columns(labels, values, xlabel, ylabel, *, annotate=True):
        fig, ax = plt.subplots(figsize=(7, 4))
        bars = ax.bar(labels, values, width=0.7 if annotate else 0.9, color=COLORS[0])
        if annotate:
            ax.bar_label(bars, labels=[f"{v:,}" for v in values], fontsize=8, padding=2)
        ax.grid(axis="x", visible=False)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        return fig

    # -- RQ1 ---------------------------------------------------------------
    def top_level_space(self):
        points = rq.global_space_by_point(self.main)
        return self._bars([p for p, _ in points], [("", [v for _, v in points])], "Configurations", powers=True,
                          fmt=lambda v: f"$10^{{{v:.1f}}}$")

    def nested_point_space(self):
        rows = sorted((r for r in self.main["points"] if r["depth"] == "2"), key=lambda r: -num(r, "model_space_log10"))
        return self._bars([r["variation_point"] for r in rows], [("", [num(r, "model_space_log10") for r in rows])],
                          "Configurations", powers=True, fmt=lambda v: f"$10^{{{v:.1f}}}$")

    def features_by_point(self):
        rows = sorted(self.main["featuresByPoint"], key=lambda r: -int(r["features"]))
        return self._bars([r["variation_point"] for r in rows], [
            (label, [int(r[column]) for r in rows]) for label, column in
            (("Boolean", "boolean_features"), ("Integer", "integer_features"), ("Abstract", "abstract_features"))
        ], "Features", stacked=True)

    def model_size_vs_space(self):
        fig, ax = plt.subplots(figsize=(7, 4.4))
        ax.scatter([num(r, "model_features") for r in self.per_set], [num(r, "model_space_log10") for r in self.per_set],
                   s=26, color=COLORS[0], edgecolors="white", linewidths=0.8)
        ax.set_xlabel("Features of the model")
        ax.set_ylabel("Configurations")
        self._powers(ax.yaxis)
        return fig

    # -- RQ2 ---------------------------------------------------------------
    def point_space(self):
        rows = self.main["points"]
        labels = ["    " * (int(r["depth"]) - 1) + r["variation_point"].split(" > ")[-1] for r in rows]
        return self._bars(labels, [
            ("Modeled", [num(r, "model_space_log10") for r in rows]),
            ("Realized", [math.log10(max(1, num(r, "observed_distinct_configurations"))) for r in rows]),
        ], "Configurations", powers=True)

    def configuration_frequency(self):
        rows = self.main["configurationFrequency"]
        return self._columns([r["cards_sharing_configuration"] for r in rows], [int(r["configurations"]) for r in rows],
                             "Different cards with the same configuration", "Configurations")

    def configuration_size(self):
        rows = self.main["configurationSize"]
        return self._columns([int(r["features_selected"]) for r in rows], [int(r["distinct_configurations"]) for r in rows],
                             "Features selected", "Configurations", annotate=False)

    def feature_usage(self):
        bins = rq.usage_histogram(self.main)
        return self._columns([b for b, _ in bins], [c for _, c in bins], "Cards that use the feature", "Features")

    def variant_distribution(self, most: int = 8):
        points = [(p, rows[:most], len(rows)) for p in rq.VARIANT_POINTS if (rows := rq.variants_of(self.main, p))]
        fig, axes = plt.subplots(-(-len(points) // 2), 2, figsize=(9, 2.7 * -(-len(points) // 2) + 1), squeeze=False)
        for ax, (point, rows, total) in zip(axes.flat, points, strict=False):
            name = point.split(" > ")[-1]
            prefix = f"{name.split()[0]} " if name.split()[0] in ("Trigger", "Triggered", "Spell") else ""
            for i, (label, column) in enumerate((("Published cards", "cards_pct_of_point"),
                                                 ("Global model", "model_pct_of_point"))):
                bars = ax.barh([p + (i - 0.5) * 0.4 for p in range(len(rows))], [num(r, column) for r in rows], height=0.4,
                               color=COLORS[i], edgecolor="white", linewidth=1, label=label)
                ax.bar_label(bars, labels=[f"{num(r, column):.2g}" if num(r, column) < 10 else f"{num(r, column):.0f}"
                                           for r in rows], fontsize=6, padding=2)
            ax.set_yticks(range(len(rows)), [r["variant"].removeprefix(prefix) for r in rows], fontsize=7)
            ax.invert_yaxis()
            ax.grid(axis="y", visible=False)
            ax.margins(x=0.12)
            ax.set_title(f"{name} ({len(rows)} of {total})", fontsize=8.5, loc="left")
            ax.set_xlabel("Share of the point (%)", fontsize=7.5)
        for ax in list(axes.flat)[len(points):]:
            ax.set_visible(False)
        if points:
            fig.legend(*axes.flat[0].get_legend_handles_labels(), fontsize=8, loc="upper left")
        return fig

    def duplicates(self):
        return self._time_line([("", self.per_set, lambda r: num(r, "indistinguishable_cards_pct"))], "Cards (%)", scatter=True)

    # -- RQ3 ---------------------------------------------------------------
    def space_vs_observed(self):
        return self._time_line([
            ("Modeled", self.cumulative, lambda r: num(r, "cumulative_model_space_log10")),
            ("Realized", self.cumulative, _realized_log10),
        ], "Configurations", powers=True)

    def coverage(self):
        return self._time_line([
            ("", self.cumulative, lambda r: _realized_log10(r) - num(r, "cumulative_model_space_log10") + 2),
        ], "Realized share of the modeled space (%)", powers=True)

    def model_growth(self):
        return self._time_line([("", self.expansions, lambda r: num(r, "cumulative_model_features"))], "Features")

    def cumulative_configurations(self):
        totals = accumulate(int(r["new_card_names"]) for r in self.expansions)
        cards = {r["expansion_order"]: total for r, total in zip(self.expansions, totals, strict=True)}
        return self._time_line([
            ("Different cards", self.expansions, lambda r: cards[r["expansion_order"]]),
            ("Different configurations", self.expansions, lambda r: num(r, "cumulative_distinct_configurations")),
        ], "Total")

    def new_configurations(self):
        return self._time_line([("", self.per_set, lambda r: num(r, "new_configurations_pct"))],
                               "New configurations (%)", scatter=True)

    def card_complexity(self):
        return self._time_line([
            ("Features, 90th percentile", self.per_set, lambda r: num(r, "p90_features_per_card")),
            ("Features, mean", self.per_set, lambda r: num(r, "mean_features_per_card")),
            ("Abilities, mean", self.per_set, lambda r: num(r, "mean_abilities_per_card")),
        ], "Per card")

    def point_evolution(self):
        dates = {r["expansion_order"]: r for r in self.expansions}
        by_point = {name: [dates[r["expansion_order"]] | r for r in self.main["pointEvolution"]
                           if r["variation_point"] == name and r["expansion_order"] in dates] for name in rq.EVOLUTION_POINTS}
        return self._time_line([
            (name.split(" > ")[-1], rows, lambda r: num(r, "cumulative_observed_distinct")) for name, rows in by_point.items()
        ], "Different configurations")

    # -- RQ4 ---------------------------------------------------------------
    def analysis_times(self):
        rows = rq.analysis_times(self.main)
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for i, (_, *marks) in enumerate(rows):
            ax.plot([min(marks), max(marks)], [i, i], color=MUTED, linewidth=1.5, zorder=1)
            for mark, color, label in zip(marks, COLORS, ("Median set", "Slowest set", "Global model"), strict=False):
                ax.scatter(mark, i, s=55, color=color, edgecolors="white", linewidths=1, zorder=2, label=label if i == 0 else None)
        ax.set_yticks(range(len(rows)), [name for name, *_ in rows])
        ax.invert_yaxis()
        ax.set_xscale("log")
        ax.set_xlabel("Seconds")
        ax.legend(fontsize=8)
        return fig

    def analysis_scaling(self):
        fig, ax = plt.subplots(figsize=(7, 4.4))
        for color, column in zip(COLORS, ("core_dead_seconds", "satisfiable_seconds", "translate_seconds"), strict=False):
            rows = self.main["analyzability"]
            ax.scatter([num(r, "model_features") for r in rows], [num(r, column) for r in rows], s=26, color=color,
                       edgecolors="white", linewidths=0.8, label=dict(rq.ANALYSES)[column])
        ax.set_yscale("log")
        ax.set_xlabel("Features of the model")
        ax.set_ylabel("Seconds")
        ax.legend(fontsize=8)
        return fig

    def enumeration_scaling(self):
        rows = self.main["enumeration"]
        fig, ax = plt.subplots(figsize=(7, 4.4))
        ax.scatter([num(r, "configurations") for r in rows], [num(r, "seconds") for r in rows], s=40, color=COLORS[0],
                   edgecolors="white", linewidths=0.8)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("Configurations of the variation point")
        ax.set_ylabel("Seconds")
        return fig

    # -- RQ5 ---------------------------------------------------------------
    def scope_space(self):
        main, other = dict(rq.global_space_by_point(self.main)), rq.global_space_by_point(self.other)
        return self._bars([p for p, _ in other], [
            ("Core and expansion sets", [main.get(p, 0.0) for p, _ in other]), ("Complete catalog", [v for _, v in other]),
        ], "Configurations", powers=True)

    def scope_growth(self):
        other = [r for r in self._dated(self.other["expansions"]) if r["cumulative_model_space_log10"]]
        return self._time_line([
            ("Core and expansion sets", self.cumulative, lambda r: num(r, "cumulative_model_space_log10")),
            ("Complete catalog", other, lambda r: num(r, "cumulative_model_space_log10")),
        ], "Configurations", powers=True)

    def set_type_complexity(self):
        rows = rq.complexity_by_set_type(self.other)
        main_types = self.main["summary"]["set_types"]
        return self._bars([r["set_type"].replace("_", " ") for r in rows], [("", [r["mean_features_per_card"] for r in rows])],
                          "Mean features per card", fmt=lambda v: f"{v:.1f}",
                          colors=[COLORS[0] if r["set_type"] in main_types else MUTED for r in rows])


def _realized_log10(row) -> float:
    return math.log10(num(row, "cumulative_distinct_configurations"))


def write_captions(path: Path, questions, findings: dict[str, list[str]], names: dict[str, str]) -> None:
    lines = []
    for question in questions:
        lines += [f"# {question.id}. {question.title}", question.question, "**In brief**",
                  "\n".join(f"- {sentence}" for sentence in findings.get(question.id, []))]
        for key in question.charts:
            title, text = CHARTS[key]
            lines += [f"## {title}", f"`{names[key]}`", text]
    path.write_text("\n\n".join(lines) + "\n", encoding="utf-8")


def remove_stale(folder: Path, written: set[str]) -> None:
    """Delete figures listed in the previous captions.md that are no longer drawn."""
    captions = folder / "captions.md"
    if not captions.is_file():
        return
    for name in re.findall(r"^`(\w+)`$", captions.read_text(encoding="utf-8"), re.M):
        if name not in written:
            for suffix in ("svg", "pdf", "png"):
                (folder / f"{name}.{suffix}").unlink(missing_ok=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--rq", nargs="+", choices=[q.id for q in rq.RESEARCH_QUESTIONS], help="Default: all.")
    parser.add_argument("--x", choices=("year", "order"), default="year")
    parser.add_argument("--min-cards", type=int, default=0, help="Hide small expansions in per-expansion plots.")
    parser.add_argument("--formats", nargs="+", default=["svg", "pdf"])
    args = parser.parse_args(argv)

    config = PipelineConfig.from_toml(args.config)
    main_data = rq.load_analysis(config.analysis_dir)
    if main_data is None or not main_data["variants"]:
        raise SystemExit(f"No up-to-date results in {config.analysis_dir}: run Phase 4 first.")
    other = rq.load_analysis(config.comparison_analysis_dir)
    folder = config.analysis_dir / "figures"
    folder.mkdir(parents=True, exist_ok=True)

    figures = Figures(folder, main_data, other, args.formats, args.x, args.min_cards)
    drawn, names = [], {}
    chosen = [q for q in rq.RESEARCH_QUESTIONS if not args.rq or q.id in args.rq]
    total = sum(len(q.charts) for q in chosen if rq.available(q, main_data, other))
    for question in chosen:
        if not rq.available(question, main_data, other):
            print(f"{question.id} skipped, there are no data. Run first: {question.missing}")
            continue
        for key in question.charts:
            draw: Callable[[], Any] = getattr(figures, key)
            names[key] = figures.save(draw(), question.id, key)
            print(f"{progress(len(names), total)} {names[key]}")
        drawn.append(question)
    if not args.rq:
        remove_stale(folder, set(names.values()))
        write_captions(folder / "captions.md", drawn, rq.findings(main_data, other), names)
    print(f"{len(names)} figures written to {folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
