"""Obtain the rules vocabulary: the Comprehensive Rules text and its taxonomy.

Both files are created the first time a phase needs them (normally Phase 2):

* the rules are downloaded from the official Wizards of the Coast URL set in
  ``[rules] url`` (a fixed version, so that runs are reproducible);
* the taxonomy is generated from the rules, and generated again when it comes
  from another rules file.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from mtg_variability.rules.comprehensive_rules import ComprehensiveRules
from mtg_variability.scripts.generate_taxonomy import generate_taxonomy

logger = logging.getLogger(__name__)

RULES_PAGE = "https://magic.wizards.com/en/rules"
_TITLE = "Magic: The Gathering Comprehensive Rules"


class RulesDownloadError(RuntimeError):
    """The Comprehensive Rules could not be downloaded."""


def ensure_rules(config: Any, session: Any = None) -> Path:
    """Path of the rules file, downloading it if it does not exist."""
    path = Path(config.comprehensive_rules_path)
    if path.is_file():
        return path

    logger.info("Downloading the Comprehensive Rules: %s -> %s", config.rules_url, path)
    content = _download(config.rules_url, path, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(content)
    temporary.replace(path)
    return path


def ensure_taxonomy(config: Any, session: Any = None) -> Path:
    """Path of the taxonomy, generating it if missing or from another rules file."""
    rules_path = ensure_rules(config, session)
    path = Path(config.taxonomy_path)
    if not path.is_file() or _source_file(path) != rules_path.name:
        logger.info("Generating the taxonomy from %s -> %s", rules_path.name, path)
        generate_taxonomy(rules_path, path)
    return path


def load_rules(config: Any) -> ComprehensiveRules:
    """Parsed Comprehensive Rules, downloaded first if needed."""
    return ComprehensiveRules.from_file(ensure_rules(config))


def _download(url: str, path: Path, session: Any) -> bytes:
    import requests

    help_text = (
        f"Check [rules] url in config.toml (current version: {RULES_PAGE}), "
        f"or save the TXT file by hand as '{path}'."
    )
    try:
        response = (session or requests).get(url, timeout=60)
        response.raise_for_status()
    except requests.RequestException as error:
        raise RulesDownloadError(f"Cannot download the Comprehensive Rules: {error}. {help_text}") from error

    # An error page or a PDF must not be stored as if it were the rules.
    if _TITLE not in response.content[:500].decode("utf-8", errors="replace"):
        raise RulesDownloadError(f"{url} is not the TXT file of the Comprehensive Rules. {help_text}")
    return response.content


def _source_file(taxonomy_path: Path) -> str | None:
    try:
        return json.loads(taxonomy_path.read_text(encoding="utf-8"))["metadata"].get("source_file")
    except (ValueError, KeyError):
        return None
