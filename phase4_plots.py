"""Draw the Phase 4 figures from the CSV files (SVG + PDF, vector).

    python phase4_plots.py                       # x axis = release year, log10 axes
    python phase4_plots.py --x order             # x axis = Phase 1 order
    python phase4_plots.py --yscale linear       # linear axes where numbers fit
    python phase4_plots.py --formats svg pdf png

Huge numbers (the model space has hundreds of digits) are drawn through their
``log10`` and labelled as powers of ten (10^50, 10^100...). Every figure has
its explanation printed under it and in ``figures/captions.md``.
Only the CSV files of Phase 4 are read, so the same data can be redrawn with
PGFPlots (LaTeX) or ggplot2 (R).
"""

from __future__ import annotations

import argparse
import csv
import json
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from mtg_variability.config import PipelineConfig  # noqa: E402

LINEAR_LIMIT_LOG10 = 300      # 10**300 still fits in a float


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def num(row, key) -> float:
    value = row.get(key, "")
    return float(value) if value not in ("", None) else float("nan")


def fractional_year(row) -> float:
    date = row.get("release_date", "")
    if len(date) >= 7 and date[:4].isdigit():
        return int(date[:4]) + (int(date[5:7]) - 1) / 12
    year = row.get("release_year", "")
    return int(year) + 0.5 if year.isdigit() else float("nan")


class Plotter:
    def __init__(self, folder: Path, formats, x_mode: str, yscale: str, captions: dict):
        self.folder, self.formats, self.x_mode, self.yscale = folder, formats, x_mode, yscale
        self.captions = captions
        self.written: list[str] = []
        plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": 0.25, "svg.fonttype": "none"})

    # -- axes helpers -----------------------------------------------------
    def x_of(self, rows):
        if self.x_mode == "order":
            return [num(r, "expansion_order") for r in rows], "Expansion (Phase 1 order)"
        return [fractional_year(r) for r in rows], "Release year"

    @staticmethod
    def year_ticks(ax, xs):
        years = [x for x in xs if x == x]
        first, last = int(min(years)), int(max(years))
        ticks = list(range(first, last + 1, 5))
        if last not in ticks:
            if last - ticks[-1] <= 2:      # too close: show the last year instead
                ticks[-1] = last
            else:
                ticks.append(last)
        ax.set_xticks(ticks)
        ax.set_xticklabels([str(t) for t in ticks])

    def power_axis(self, ax, ylabel):
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"$10^{{{v:g}}}$"))
        ax.set_ylabel(ylabel)

    def figure(self, key, size=(7, 4.4)):
        fig, ax = plt.subplots(figsize=size)
        return fig, ax

    def save(self, fig, key):
        title, text = self.captions[key]["title"], self.captions[key]["description"]
        fig.suptitle(title, fontsize=10, fontweight="bold")
        fig.text(0.01, 0.01, "\n".join(textwrap.wrap(text, 105)), fontsize=7, va="bottom", ha="left")
        fig.tight_layout(rect=(0, 0.2, 1, 0.97))
        for fmt in self.formats:
            fig.savefig(self.folder / f"{key}.{fmt}")
        plt.close(fig)
        self.written.append(key)

    def space_series(self, log_values: list[float]):
        """(values to plot, is_log). Linear only if every value fits a float."""
        finite = [v for v in log_values if v == v]
        if self.yscale == "linear" and finite and max(finite) < LINEAR_LIMIT_LOG10:
            return [10 ** v if v == v else v for v in log_values], False
        return log_values, True

    def line(self, key, rows, series, ylabel, *, log_numbers=False, kind="line", ylog_note=True):
        fig, ax = self.figure(key)
        xs, xlabel = self.x_of(rows)
        for label, column in series:
            ys = [num(r, column) for r in rows]
            pairs = [(x, y) for x, y in zip(xs, ys) if x == x and y == y]
            if not pairs:
                continue
            is_log = log_numbers
            if log_numbers:
                ys2, is_log = self.space_series([p[1] for p in pairs])
                pairs = list(zip([p[0] for p in pairs], ys2))
            (ax.scatter if kind == "scatter" else ax.plot)(*zip(*pairs), label=label, **({"s": 6} if kind == "scatter" else {"marker": "o", "ms": 2.2}))
        ax.set_xlabel(xlabel)
        if log_numbers and is_log:
            self.power_axis(ax, ylabel + " (powers of ten)")
        else:
            ax.set_ylabel(ylabel)
        if self.x_mode == "date" or self.x_mode == "year":
            self.year_ticks(ax, xs)
        ax.legend(fontsize=7)
        self.save(fig, key)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--x", choices=("year", "order"), default="year")
    parser.add_argument("--yscale", choices=("log", "linear"), default="log")
    parser.add_argument("--min-cards", type=int, default=0, help="Hide small expansions in per-expansion plots.")
    parser.add_argument("--formats", nargs="+", default=["svg", "pdf"])
    args = parser.parse_args(argv)

    config = PipelineConfig.from_toml(args.config)
    analysis = config.analysis_dir
    folder = analysis / "figures"
    folder.mkdir(parents=True, exist_ok=True)
    captions = json.loads((analysis / "chart_descriptions.json").read_text(encoding="utf-8"))
    expansions = read(analysis / "expansions.csv")
    if args.x == "year":
        expansions = [r for r in expansions if fractional_year(r) == fractional_year(r)]
    per = [r for r in expansions if float(r["cards_in_expansion"]) >= args.min_cards]
    cum = [r for r in expansions if r["cumulative_model_space_log10"]]
    plot = Plotter(folder, args.formats, "year" if args.x == "year" else "order", args.yscale, captions)

    # cumulative coverage: log10 of the percentage observed / model space
    for r in cum:
        r["_observed_log10"] = str(__import__("math").log10(float(r["cumulative_distinct_configurations"])))
        r["_pct_log10"] = str(float(r["_observed_log10"]) - float(r["cumulative_model_space_log10"]) + 2)

    plot.line("space_vs_observed", cum, [("model of expansions 1..k (exact count, upper bound)", "cumulative_model_space_log10"),
                                          ("distinct configurations observed in 1..k", "_observed_log10")],
              "number of configurations", log_numbers=True)
    plot.line("coverage", cum, [("observed / model space", "_pct_log10")], "% of the model space observed", log_numbers=True)
    plot.line("model_growth", cum, [("features of the cumulative model", "cumulative_model_features")] if cum else [], "features")
    plot.line("new_configurations", per, [("new configurations", "new_configurations")], "new configurations per expansion", kind="scatter")
    plot.line("cumulative_configurations", per, [("cumulative distinct configurations", "cumulative_distinct_configurations")], "configurations")
    plot.line("duplicates", per, [("cards sharing a configuration", "indistinguishable_cards_pct")], "% of cards", kind="scatter")
    plot.line("card_complexity", per, [("mean features per card", "mean_features_per_card"),
                                        ("90th percentile", "p90_features_per_card"),
                                        ("mean abilities per card", "mean_abilities_per_card")], "per card")
    plot.line("model_per_expansion", per, [("features", "model_features"), ("constraints", "model_constraints")], "count", kind="scatter")

    # where the space lives / per variation point (global model)
    points = read(analysis / "variation_points.csv")
    top = [r for r in points if r["depth"] == "1"]
    fig, ax = plot.figure("top_level_space")
    ax.barh([r["variation_point"] for r in top], [float(r["model_space_log10"]) for r in top])
    ax.set_xlabel("configurations of the point (powers of ten)")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"$10^{{{v:g}}}$"))
    ax.invert_yaxis()
    plot.save(fig, "top_level_space")

    deep = [r for r in points if r["depth"] in ("1", "2", "3")]
    fig, ax = plt.subplots(figsize=(7, max(4.5, 0.2 * len(deep))))
    ypos = range(len(deep))
    ax.barh([y - 0.2 for y in ypos], [float(r["model_space_log10"]) for r in deep], height=0.4, label="model space")
    ax.barh([y + 0.2 for y in ypos], [__import__("math").log10(max(1, float(r["observed_distinct_configurations"]))) for r in deep],
            height=0.4, label="observed distinct configurations")
    ax.set_yticks(list(ypos)); ax.set_yticklabels([r["variation_point"] for r in deep], fontsize=6)
    ax.invert_yaxis(); ax.legend(fontsize=7)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"$10^{{{v:g}}}$"))
    ax.set_xlabel("configurations (powers of ten)")
    plot.save(fig, "point_space")

    # evolution of a few variation points
    evolution = read(analysis / "variation_point_evolution.csv")
    chosen = ["Text Rules > Keyword Abilities", "Text Rules > Triggered Abilities", "Text Rules > Activated Abilities",
              "Text Rules > Static Abilities", "Mana Cost", "Type Line > Creature subtypes"]
    fig, ax = plot.figure("point_evolution")
    all_x = []
    for name in chosen:
        series = [r for r in evolution if r["variation_point"] == name]
        xs, _ = plot.x_of(series)
        ys = [num(r, "cumulative_observed_distinct") for r in series]
        pairs = [(x, y) for x, y in zip(xs, ys) if x == x]
        if pairs:
            ax.plot(*zip(*pairs), label=name.replace("Text Rules > ", "TR > ")); all_x += [p[0] for p in pairs]
    ax.set_yscale("log"); ax.set_ylabel("cumulative distinct configurations of the point")
    ax.set_xlabel("Release year" if args.x == "year" else "Expansion (Phase 1 order)")
    if args.x == "year" and all_x:
        plot.year_ticks(ax, all_x)
    ax.legend(fontsize=6)
    plot.save(fig, "point_evolution")

    (folder / "captions.md").write_text(
        "\n\n".join(f"## {captions[k]['title']}\n\n`{k}`\n\n{captions[k]['description']}" for k in plot.written), encoding="utf-8")
    print(f"Figures written to {folder}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
