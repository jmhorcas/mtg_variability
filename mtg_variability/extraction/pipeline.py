import logging
from dataclasses import dataclass
from typing import Sequence

from mtg_variability.extraction.models import Expansion
from mtg_variability.extraction.models import ExtractionResult
from mtg_variability.extraction.protocols import (
    CardDataProvider,
    ExtractionRepository,
)
from mtg_variability.utils.progress import progress
from mtg_variability.utils.timer import Timer


logger = logging.getLogger(__name__)


class DownloadPipeline:
    """Orchestrates the extraction and persistence of MTG data."""

    def __init__(
        self,
        provider: CardDataProvider,
        repository: ExtractionRepository,
        force: bool = False,
    ):
        self.provider = provider
        self.repository = repository
        self.force = force      # download again even if the CSV already exists

    def run(self) -> ExtractionResult:
        logger.info("Starting MTG data extraction")

        with Timer(
            message="Total extraction time",
            logger=logger.info,
        ):
            expansions = self.provider.get_expansions()

            self.repository.save_expansions(expansions)

            failed: list[str] = []
            downloaded = 0
            skipped = 0

            for index, expansion in enumerate(expansions, start=1):
                done = progress(index, len(expansions))

                if not self.force and self.repository.has_expansion(expansion, index):
                    logger.info("%s %s [%s]: already downloaded, skipping", done, expansion.name, expansion.code)
                    skipped += 1
                    continue

                try:
                    with Timer(
                        message=f"Downloading {expansion.code}",
                        logger=logger.info,
                    ):
                        cards = self.provider.get_cards(expansion.code)
                        self.repository.save_cards(expansion, cards, index)

                    downloaded += 1

                    logger.info(
                        "%s %s [%s]: %d cards saved",
                        done,
                        expansion.name,
                        expansion.code,
                        len(cards),
                    )

                except Exception:
                    logger.exception(
                        "%s Failed to download expansion %s",
                        done,
                        expansion.code,
                    )
                    failed.append(expansion.code)

        return ExtractionResult(
            total_expansions=len(expansions),
            downloaded=downloaded,
            skipped=skipped,
            failed=failed,
        )