"""Orchestrator for the MTG variability pipeline.

The phases are independent (each reads the files written by the previous
one), so any subset can be run::

    python main.py                    # phases 2 and 3 (offline)
    python main.py --phases 1 2 3     # include the download
    python main.py --phases 3 --validate
    python main.py --phases 2 3 4 --set-types expansion
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from mtg_variability.config import PipelineConfig

logger = logging.getLogger("mtg_variability_pipeline")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument(
        "--phases", type=int, nargs="+", choices=(1, 2, 3, 4), default=[2, 3],
        help="Phases to run (default: 2 3; phase 1 needs network access; 4 = analysis).",
    )
    parser.add_argument(
        "--set-types", nargs="+", metavar="TYPE",
        help="Phases 2-3 only for these Scryfall set types (e.g. expansion).",
    )
    parser.add_argument(
        "--validate", action="store_true",
        help="After phase 3, check that models accept every observed card.",
    )
    args = parser.parse_args(argv)

    config = PipelineConfig.from_toml(args.config)
    config.configure_logging()

    if 1 in args.phases:
        from phase1_download import run_phase1

        if run_phase1(config):
            logger.error("Phase 1 finished with failed expansions.")
            return 1

    if 2 in args.phases:
        from phase2_variability import run_phase2

        if run_phase2(config=config, expansion_code=None, set_types=args.set_types):
            logger.error("Phase 2 finished with failed expansions.")
            return 1

    if 3 in args.phases:
        from phase3_featuremodel import Phase3Options, run_phase3, validate_outputs

        paths = run_phase3(args.config, Phase3Options(set_types=args.set_types))
        if args.validate and not validate_outputs(config, paths, set_types=args.set_types):
            logger.error("Some observed cards are not covered by the models.")
            return 1

    if 4 in args.phases:
        from mtg_variability.analysis.phase4 import Phase4Options, run_phase4

        run_phase4(
            args.config,
            Phase4Options(set_types=tuple(args.set_types) if args.set_types else None),
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
