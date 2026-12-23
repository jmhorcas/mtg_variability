"""Restrict Phases 2-4 to some Scryfall set types (``expansion``, ``core``...) and dates.

Phase 1 downloads every set; the type of each one (``set_type`` in Scryfall,
column ``type`` of ``all_expansions.csv``) lets the later phases analyse only a
subset without downloading again. Scryfall's types are: core, expansion,
masters, alchemy, masterpiece, arsenal, from_the_vault, spellbook,
premium_deck, duel_deck, draft_innovation, treasure_chest, commander,
planechase, archenemy, vanguard, funny, starter, box, promo, token,
memorabilia, minigame.

The catalog also lists announced sets, with only their previewed cards. ``released_until``
leaves out the sets released after a date.
"""

from __future__ import annotations

import csv
import logging
from collections.abc import Iterable
from pathlib import Path

logger = logging.getLogger(__name__)


def read_set_types(expansions_file: Path) -> dict[str, str]:
    """``{code: set_type}`` from the Phase 1 catalog (empty if it has no types)."""
    path = Path(expansions_file)
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {
            row["code"].upper(): (row.get("type") or "").strip().lower()
            for row in csv.DictReader(handle)
            if row.get("code")
        }


def released_codes(expansions_file: Path, released_until: str) -> set[str]:
    """Codes of the sets released on that date (YYYY-MM-DD) or before, or without a date."""
    with Path(expansions_file).open(encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row.get("code")]
    late = sorted(row["code"].upper() for row in rows if (row.get("release_date") or "") > released_until)
    if late:
        logger.info("Sets released after %s, left out: %s", released_until, ", ".join(late))
    return {row["code"].upper() for row in rows} - set(late)


def allowed_codes(
    expansions_file: Path, set_types: Iterable[str] | None, released_until: str = ""
) -> set[str] | None:
    """Codes of the sets of those types released up to that date; ``None`` means no filter."""
    wanted = {t.strip().lower() for t in (set_types or ()) if t.strip()}
    released = released_codes(expansions_file, released_until) if released_until else None
    if not wanted:
        return released
    types = read_set_types(expansions_file)
    if not any(types.values()):
        raise ValueError(
            "The expansion catalog has no set types (was it downloaded from Scryfall?). "
            "Re-run Phase 1 or remove --set-types."
        )
    unknown = wanted - set(types.values())
    if unknown:
        logger.warning("Set types not present in the catalog: %s (available: %s)",
                       sorted(unknown), sorted(set(types.values())))
    codes = {code for code, kind in types.items() if kind in wanted and (released is None or code in released)}
    logger.info("Restricting to set types %s: %d of %d sets", sorted(wanted), len(codes), len(types))
    return codes
