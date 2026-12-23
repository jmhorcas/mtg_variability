"""Phase 4, RQ4: how long the automated analyses of the models take.

    python phase4_analyzability.py               # every model in scope + the global one
    python phase4_analyzability.py --limit 10    # quick try

Times each analysis with Flamapy and Z3 on the models of Phase 3, one after the
other in a single process (running them in parallel would distort the times).
Run it with the computer idle. Writes ``analyzability.csv`` and
``enumeration.csv`` in the analysis folder.
"""

from __future__ import annotations

import argparse
import csv
import logging
import statistics
import time
from collections.abc import Callable
from itertools import islice
from pathlib import Path
from typing import Any

from flamapy.metamodels.configuration_metamodel.models.configuration import Configuration
from flamapy.metamodels.fm_metamodel.transformations import UVLReader
from flamapy.metamodels.z3_metamodel.operations import (
    Z3Backbone,
    Z3FalseOptionalFeatures,
    Z3Satisfiable,
    Z3SatisfiableConfiguration,
)
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3

from mtg_variability.analysis import dictionary
from mtg_variability.analysis.counting import ConfigurationCounter
from mtg_variability.analysis.points import collect_points
from mtg_variability.analysis.z3_count import z3_count
from mtg_variability.config import PipelineConfig
from mtg_variability.feature_model.validation import CardConfigurationEncoder, read_cards
from mtg_variability.rules.source import load_rules
from mtg_variability.utils.expansion_files import split_stem
from mtg_variability.utils.progress import progress, tracked
from mtg_variability.utils.set_types import allowed_codes
from mtg_variability.variability.text_rules import TextRuleClassifier

logger = logging.getLogger("phase4_analyzability")

GLOBAL_NAME = "ALL_EXPANSIONS"


def timed(action: Callable[[], Any], repeat: int = 1) -> tuple[Any, float]:
    """Result and median time of ``repeat`` executions."""
    seconds = []
    for _ in range(repeat):
        start = time.perf_counter()
        result = action()
        seconds.append(time.perf_counter() - start)
    return result, round(statistics.median(seconds), 6)


def measure_model(path: Path, cards: list, classifier: TextRuleClassifier, repeat: int) -> dict[str, Any]:
    model, read = timed(lambda: UVLReader(str(path)).transform(), repeat)
    _, count = timed(lambda: ConfigurationCounter(model).count(), repeat)
    z3_model, translate = timed(lambda: FmToZ3(model).transform(), repeat)
    satisfiable, sat = timed(lambda: Z3Satisfiable().execute(z3_model).get_result(), repeat)

    encoder = CardConfigurationEncoder(model, classifier)

    def check(configuration: Configuration) -> bool:
        operation = Z3SatisfiableConfiguration()
        operation.set_configuration(configuration)
        return operation.execute(z3_model).get_result()

    configurations = [Configuration(encoder.encode(card)) for card in cards]
    card_times = [timed(lambda c=c: check(c))[1] for c in configurations]
    backbone, core_dead = timed(lambda: Z3Backbone().execute(z3_model).get_result())
    false_optional, optional = timed(lambda: Z3FalseOptionalFeatures().execute(z3_model).get_result())

    return {
        "model_features": len(model.get_features()), "model_constraints": len(model.get_constraints()),
        "read_seconds": read, "count_seconds": count, "translate_seconds": translate,
        "satisfiable_seconds": sat, "card_seconds": round(statistics.fmean(card_times), 6) if card_times else "",
        "core_dead_seconds": core_dead, "false_optional_seconds": optional, "satisfiable": bool(satisfiable),
        "core_features": len(backbone["core"]), "dead_features": len(backbone["dead"]),
        "false_optional_features": len(false_optional),
    }


def measure_enumeration(global_path: Path, limit: int) -> list[dict[str, Any]]:
    """Time to enumerate with Z3 every variation point with up to ``limit`` configurations."""
    model = UVLReader(str(global_path)).transform()
    counter = ConfigurationCounter(model)
    sizes = [(point, counter.count_by_name(point.name)) for point in collect_points(model)]
    small = [(point, size) for point, size in sizes if 1 < size <= limit]
    rows = []
    for point, size in tracked(small, "variation points enumerated", logger.info):
        found, seconds = timed(lambda: z3_count(model, point.name, size, limit))
        rows.append({"variation_point": point.path, "configurations": found, "seconds": seconds})
    return rows


def write(path: Path, columns, rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[c for c, _ in columns])
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--limit", type=int, help="Only the first N expansions (and the global model).")
    parser.add_argument("--repeat", type=int, default=3, help="Repetitions of the fast analyses; the median is kept.")
    parser.add_argument("--cards", type=int, default=5, help="Cards checked per model.")
    parser.add_argument("--enumerate-up-to", type=int, default=2000,
                        help="Enumerate variation points with up to this many configurations.")
    args = parser.parse_args(argv)

    config = PipelineConfig.from_toml(args.config)
    config.configure_logging()
    classifier = TextRuleClassifier.from_rules(load_rules(config))
    allowed = allowed_codes(config.expansions_file, config.set_types, config.released_until)
    paths = [
        path for path in sorted(config.uvl_output_dir.glob("*.uvl"))
        if path.stem != GLOBAL_NAME and (allowed is None or split_stem(path.stem)[1].upper() in allowed)
    ][: args.limit]
    if not paths:
        raise SystemExit(f"No models in {config.uvl_output_dir}: run Phase 3 first.")

    def cards_of(path: Path, amount: int) -> list:
        index, code = split_stem(path.stem)
        files = sorted(config.products_dir.glob(f"{index:04d}-{code}-*.csv"))
        return list(islice(read_cards(files[0]), amount)) if files else []

    global_path = config.uvl_output_dir / f"{GLOBAL_NAME}.uvl"
    config.analysis_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for number, path in enumerate([*paths, global_path], start=1):
        index, code = split_stem(path.stem)
        if path == global_path:
            logger.info("Analysing the global model, the slowest one: it takes a few minutes")
        cards = cards_of(path, args.cards) if path != global_path else [c for p in paths[:: max(1, len(paths) // args.cards)] for c in cards_of(p, 1)]
        rows.append({"expansion_order": index or "", "expansion_code": code,
                     **measure_model(path, cards, classifier, args.repeat)})
        logger.info("%s %s: %d features, satisfiable in %.2f s, core and dead features in %.2f s",
                    progress(number, len(paths) + 1), code,
                    rows[-1]["model_features"], rows[-1]["satisfiable_seconds"], rows[-1]["core_dead_seconds"])
        write(config.analysis_dir / "analyzability.csv", dictionary.ANALYZABILITY_COLUMNS, rows)

    write(config.analysis_dir / "enumeration.csv", dictionary.ENUMERATION_COLUMNS,
          measure_enumeration(global_path, args.enumerate_up_to))
    logger.info("Written to %s", config.analysis_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
