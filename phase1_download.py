"""Phase 1: download every Magic: The Gathering card from Scryfall.

    python phase1_download.py                     # bulk data (recommended by Scryfall)
    python phase1_download.py --source api        # /cards/search set by set (2 requests/s)
    python phase1_download.py --limit-sets 3      # quick trial: first 3 sets
    python phase1_download.py --sets LEA 2ED      # only these sets
    python phase1_download.py --refresh           # download everything again
    python phase1_download.py --clean             # move data from an older source aside first

Output: ``data/expansions/all_expansions.csv`` (chronological catalog) and one
CSV per set, ``data/cards/0001-LEA-Limited Edition Alpha.csv``. The index prefix
is the order used by Phases 2-4. Set ``contact`` in the ``[scryfall]`` section of
config.toml: Scryfall asks every application to identify itself.
"""

from __future__ import annotations

import argparse
import csv
import logging
import shutil
import sys
from pathlib import Path

from mtg_variability.config import PipelineConfig
from mtg_variability.extraction.persistence.csv_repository import CSVRepository
from mtg_variability.extraction.pipeline import DownloadPipeline
from mtg_variability.extraction.scryfall.adapters import build_provider
from mtg_variability.extraction.scryfall.options import ScryfallOptions

logger = logging.getLogger(__name__)

SCHEMA_MARKER = "oracle_id"       # column that only Scryfall-based CSVs have


class IncompatibleDataset(RuntimeError):
    """Existing CSVs come from another source (e.g. the old mtgsdk download)."""


def check_dataset_source(products_dir: Path) -> None:
    """Refuse to mix Scryfall rows with files written by another source.

    Skipping "already downloaded" sets would silently keep old data whose set
    list, order and columns differ.
    """
    for path in sorted(Path(products_dir).glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            header = next(csv.reader(handle), [])
        if SCHEMA_MARKER not in header:
            raise IncompatibleDataset(
                f"{path.name} was not downloaded from Scryfall (no '{SCHEMA_MARKER}' column). "
                "Run with --clean to move the old data aside and start again."
            )
        return


def move_old_data_aside(config: PipelineConfig) -> Path:
    """Move data of an older source (and what Phases 2-3 derived from it) to a backup."""
    backup = config.data_dir / "backup_previous_source"
    backup.mkdir(parents=True, exist_ok=True)
    for source in (config.products_dir, config.expansions_file, config.variability_dir, config.uvl_output_dir):
        source = Path(source)
        if source.exists():
            target = backup / source.name
            if target.exists():
                shutil.rmtree(target) if target.is_dir() else target.unlink()
            shutil.move(str(source), str(target))
    config.ensure_directories()
    return backup


def build_options(config: PipelineConfig, **overrides) -> ScryfallOptions:
    return ScryfallOptions.from_mapping(config.scryfall, base_dir=config.data_dir.parent, **overrides)


def run_phase1(
    config: PipelineConfig,
    *,
    options: ScryfallOptions | None = None,
    force: bool = False,
    clean: bool = False,
    provider=None,
) -> list[str]:
    """Execute Phase 1; returns the codes of the sets that failed."""
    if clean:
        logger.info("Old data moved to %s", move_old_data_aside(config))
    config.ensure_directories()
    check_dataset_source(config.products_dir)
    options = options or build_options(config)

    if not options.contact:
        logger.warning("[scryfall] contact is empty: Scryfall asks applications to identify themselves.")
    logger.info("=== Phase 1: Scryfall (%s) -> %s ===", options.source, config.products_dir)

    provider = provider or build_provider(options)
    repository = CSVRepository(products_dir=config.products_dir, expansions_file=config.expansions_file)
    result = DownloadPipeline(provider=provider, repository=repository, force=force).run()

    logger.info(
        "Phase 1 summary: %d expansions, %d downloaded, %d skipped, %d failed",
        result.total_expansions, result.downloaded, result.skipped, len(result.failed),
    )
    return result.failed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--source", choices=("bulk", "api"))
    parser.add_argument("--sets", nargs="+", metavar="CODE", help="Only these set codes.")
    parser.add_argument("--limit-sets", type=int, help="Only the first N sets (chronological).")
    parser.add_argument("--refresh", action="store_true", help="Download again even if CSVs exist.")
    parser.add_argument("--clean", action="store_true", help="Move data from an older source aside first.")
    args = parser.parse_args(argv)

    config = PipelineConfig.from_toml(args.config)
    config.configure_logging()
    options = build_options(
        config,
        source=args.source,
        only_sets=tuple(args.sets) if args.sets else None,
        limit_sets=args.limit_sets,
    )
    try:
        failed = run_phase1(config, options=options, force=args.refresh, clean=args.clean)
    except IncompatibleDataset as error:
        logger.error("%s", error)
        return 2
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
