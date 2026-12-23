"""Shared fixtures: the real rules file and taxonomy of the project."""

from pathlib import Path

import pytest

from mtg_variability.config import PipelineConfig
from mtg_variability.rules.source import RulesDownloadError, ensure_rules, ensure_taxonomy

CONFIG = PipelineConfig.from_toml(Path(__file__).parents[1] / "config.toml")


@pytest.fixture(scope="session")
def rules_file() -> Path:
    """Comprehensive Rules, downloaded on first use (skipped without network)."""
    try:
        return ensure_rules(CONFIG)
    except RulesDownloadError as error:
        pytest.skip(str(error))


@pytest.fixture(scope="session")
def taxonomy_file(rules_file) -> Path:
    return ensure_taxonomy(CONFIG)
