"""Scryfall implementations of the ``CardDataProvider`` port."""

from __future__ import annotations

import csv
import logging
from collections.abc import Iterable, Iterator
from dataclasses import fields
from pathlib import Path
from typing import Any

from mtg_variability.extraction.models import Card, Expansion
from mtg_variability.extraction.scryfall.bulk import BulkStore
from mtg_variability.extraction.scryfall.client import (
    API,
    ScryfallClient,
    ScryfallNotFound,
)
from mtg_variability.extraction.scryfall.mapper import (
    card_to_attributes,
    collector_key,
    expansion_order_key,
    is_game_card,
    set_to_expansion,
)
from mtg_variability.extraction.scryfall.options import ScryfallOptions

logger = logging.getLogger(__name__)


class _ScryfallProvider:
    """Common part: the catalog of sets and the card filtering/mapping."""

    def __init__(self, options: ScryfallOptions, client: ScryfallClient) -> None:
        self._options = options
        self._client = client

    # -- CardDataProvider.get_expansions ------------------------------------
    def get_expansions(self) -> list[Expansion]:
        """Chronological catalog of sets (``/sets``, one request)."""
        sets = self._client.get(f"{API}/sets").get("data", [])
        expansions = [set_to_expansion(item) for item in sets]
        expansions = [e for e in expansions if self._wanted(e)]
        expansions.sort(key=expansion_order_key)
        if self._options.limit_sets:
            expansions = expansions[: self._options.limit_sets]
        return expansions

    def _wanted(self, expansion: Expansion) -> bool:
        if expansion.type in self._options.exclude_set_types:
            return False
        if not self._options.include_digital and expansion.digital:
            return False
        only = {code.upper() for code in self._options.only_sets}
        return not only or expansion.code in only

    # -- shared mapping -----------------------------------------------------
    def _to_cards(self, raw_cards: Iterable[dict[str, Any]]) -> list[Card]:
        seen: set[str] = set()
        selected = []
        for raw in raw_cards:
            identifier = raw.get("id")
            if identifier in seen or not is_game_card(raw, self._options):
                continue
            seen.add(identifier)
            selected.append(raw)
        selected.sort(key=lambda r: (collector_key(r.get("collector_number")), r.get("id", "")))
        return [
            Card(
                id=raw.get("id"),
                multiverse_id=(raw.get("multiverse_ids") or [None])[0],
                number=raw.get("collector_number"),
                attributes=card_to_attributes(raw),
            )
            for raw in selected
        ]


class ScryfallApiAdapter(_ScryfallProvider):
    """One paginated ``/cards/search`` per set (slow: 2 requests/second)."""

    def get_cards(self, expansion_code: str) -> list[Card]:
        params = {
            "q": f"e:{expansion_code.lower()}",
            "unique": "prints",              # every printing, not one per Oracle card
            "order": "set",
            "include_variations": "true",
            "include_extras": str(self._options.include_extras).lower(),
        }
        try:
            raw = list(self._client.paginate(f"{API}/cards/search", params))
        except ScryfallNotFound:              # a set without searchable cards
            return []
        return self._to_cards(raw)


class ScryfallBulkAdapter(_ScryfallProvider):
    """Cards read from the local, per-set split of the daily bulk file."""

    def __init__(self, options: ScryfallOptions, client: ScryfallClient, store: BulkStore | None = None) -> None:
        super().__init__(options, client)
        self._store = store or BulkStore(options, client)
        self._ready = False

    def _ensure_bulk(self) -> None:
        if not self._ready:
            self._store.ensure()
            self._ready = True

    def get_expansions(self) -> list[Expansion]:
        # Download and split the bulk file *before* the per-set loop: a problem
        # there is systemic, and must stop the run once instead of failing 700 times.
        self._ensure_bulk()
        return super().get_expansions()

    def get_cards(self, expansion_code: str) -> list[Card]:
        self._ensure_bulk()
        return self._to_cards(self._store.read_set(expansion_code))


class StoredBulkAdapter(ScryfallBulkAdapter):
    """The data of the last download, without the network: same sets, same cards.

    To write the CSVs again after a change in the mapping, with the study on the same data.
    """

    def __init__(self, options: ScryfallOptions, expansions_file: Path) -> None:
        super().__init__(options, ScryfallClient(options))
        self._expansions_file = Path(expansions_file)

    def _ensure_bulk(self) -> None:
        if not (self._store.sets_dir / "_complete").is_file():
            raise FileNotFoundError(f"There is no stored bulk file in {self._store.cache_dir}: download it first.")

    def get_expansions(self) -> list[Expansion]:
        self._ensure_bulk()
        with self._expansions_file.open(encoding="utf-8-sig", newline="") as handle:
            return [Expansion(**{f.name: row.get(f.name) for f in fields(Expansion)}) for row in csv.DictReader(handle)]


def build_provider(options: ScryfallOptions, client: ScryfallClient | None = None):
    """Provider for ``options.source`` (``"bulk"`` or ``"api"``)."""
    client = client or ScryfallClient(options)
    return ScryfallBulkAdapter(options, client) if options.source == "bulk" else ScryfallApiAdapter(options, client)
