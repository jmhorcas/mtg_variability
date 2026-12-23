"""Scryfall bulk data: download once, split by set, read set by set.

The ``default_cards`` file (~0.5 GB JSON array) is too big to load at once, so
it is streamed and split into one small JSON-lines file per set.
"""

from __future__ import annotations

import gzip
import json
import logging
import shutil
import time
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from mtg_variability.extraction.scryfall.client import API, ScryfallClient, ScryfallError
from mtg_variability.extraction.scryfall.options import ScryfallOptions

logger = logging.getLogger(__name__)

_FLUSH_EVERY = 5000        # buffered cards before appending to the per-set files


def iter_json_array(path: Path, chunk_size: int = 1 << 20) -> Iterator[dict[str, Any]]:
    """Yield the objects of a top-level JSON array without loading the file."""
    decoder = json.JSONDecoder()
    buffer, position, started, finished = "", 0, False, False

    with _open_text(path) as handle:
        while not finished:
            chunk = handle.read(chunk_size)
            finished = not chunk
            buffer = buffer[position:] + chunk
            position = 0
            while True:
                while position < len(buffer) and buffer[position] in " \t\r\n,":
                    position += 1
                if position >= len(buffer):
                    break
                if not started:
                    if buffer[position] != "[":
                        raise ValueError(f"{path} is not a JSON array")
                    started, position = True, position + 1
                    continue
                if buffer[position] == "]":
                    return
                try:
                    obj, end = decoder.raw_decode(buffer, position)
                except json.JSONDecodeError:
                    if finished:
                        raise
                    break                       # object cut by the chunk: read more
                yield obj
                position = end


# Scryfall now publishes bulk files as JSON Lines (``jsonl_download_uri``, one card
# per line); the older single JSON array (``download_uri``) is still understood.
DOWNLOAD_KEYS = ("jsonl_download_uri", "download_uri")


def _open_text(path: Path):
    """Text handle of a bulk file, transparently un-gzipping if needed."""
    with Path(path).open("rb") as raw:
        gzipped = raw.read(2) == b"\x1f\x8b"
    return gzip.open(path, "rt", encoding="utf-8") if gzipped else Path(path).open(encoding="utf-8")


def iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    """Yield one object per non-empty line."""
    with _open_text(path) as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def iter_cards(path: Path) -> Iterator[dict[str, Any]]:
    """Cards of a bulk file in either format (detected from the first character)."""
    with _open_text(path) as handle:
        first = ""
        while not first.strip():
            chunk = handle.read(1)
            if not chunk:
                return
            first = chunk
    yield from iter_json_array(path) if first == "[" else iter_jsonl(path)


def download_url(entry: dict[str, Any]) -> str:
    """URL of the preferred file format offered by a bulk-data object."""
    for key in DOWNLOAD_KEYS:
        if entry.get(key):
            return entry[key]
    raise KeyError(f"no download link in {sorted(entry)}")


def find_bulk_entry(client: ScryfallClient, bulk_type: str) -> dict[str, Any]:
    """Metadata (``download_uri``, ``updated_at``...) of one bulk file.

    The single-object endpoint ``/bulk-data/<type>`` is asked first (it is the
    one that always carries ``download_uri``). If it does not, the list at
    ``/bulk-data`` and then the object's own ``uri`` are tried. The error shows
    the keys received so a change in the API is easy to diagnose.
    """
    seen: list[str] = []

    def usable(entry: Any) -> dict[str, Any] | None:
        if isinstance(entry, dict):
            seen.append(f"{entry.get('type', '?')}: {sorted(entry)}")
            if any(entry.get(key) for key in DOWNLOAD_KEYS):
                return entry
        return None

    try:
        entry = usable(client.get(f"{API}/bulk-data/{bulk_type}"))
        if entry:
            return entry
    except ScryfallError as error:       # e.g. 404 for an unknown type
        seen.append(f"/bulk-data/{bulk_type} -> {error}")

    for item in client.get(f"{API}/bulk-data").get("data", []):
        if item.get("type") != bulk_type:
            continue
        entry = usable(item)
        if entry:
            return entry
        if item.get("uri"):
            entry = usable(client.get(item["uri"]))
            if entry:
                return entry

    raise ScryfallError(
        0, f"no download link ({" / ".join(DOWNLOAD_KEYS)}) found for bulk type {bulk_type!r}; received: {'; '.join(seen) or 'nothing'}"
    )


class BulkStore:
    """Local copy of a bulk file and its per-set split."""

    def __init__(self, options: ScryfallOptions, client: ScryfallClient) -> None:
        self._options = options
        self._client = client
        self.cache_dir = Path(options.cache_dir)
        self.bulk_path = self.cache_dir / f"{options.bulk_type}.bulk"   # JSONL or JSON array
        self.sets_dir = self.cache_dir / f"{options.bulk_type}_by_set"

    def _fresh(self) -> bool:
        if not self.bulk_path.is_file():
            return False
        age_hours = (time.time() - self.bulk_path.stat().st_mtime) / 3600
        return age_hours <= self._options.bulk_max_age_hours

    def ensure(self, force: bool = False) -> Path:
        """Download (if missing/old) and split the bulk file; return the split dir."""
        if force or not self._fresh():
            entry = find_bulk_entry(self._client, self._options.bulk_type)
            logger.info("Downloading Scryfall %s (updated %s)", entry.get("type"), entry.get("updated_at"))
            self._client.download(download_url(entry), self.bulk_path)
            shutil.rmtree(self.sets_dir, ignore_errors=True)
        if not (self.sets_dir / "_complete").is_file():
            self.partition()
        return self.sets_dir

    def partition(self) -> int:
        """Split the bulk file into ``<SET>.jsonl`` files; return the card count."""
        logger.info("Splitting the bulk file by set")
        temp = self.sets_dir.with_name(self.sets_dir.name + ".tmp")
        shutil.rmtree(temp, ignore_errors=True)
        temp.mkdir(parents=True)
        pending: dict[str, list[str]] = defaultdict(list)
        count = buffered = 0

        def flush() -> None:
            for code, lines in pending.items():
                with (temp / f"{code}.jsonl").open("a", encoding="utf-8") as handle:
                    handle.write("\n".join(lines) + "\n")
            pending.clear()

        for card in iter_cards(self.bulk_path):
            pending[str(card.get("set", "")).upper()].append(json.dumps(card, separators=(",", ":")))
            count, buffered = count + 1, buffered + 1
            if buffered >= _FLUSH_EVERY:
                flush()
                buffered = 0
        flush()
        (temp / "_complete").write_text(str(count), encoding="utf-8")
        shutil.rmtree(self.sets_dir, ignore_errors=True)
        temp.rename(self.sets_dir)
        logger.info("Bulk data split into %d cards", count)
        return count

    def read_set(self, code: str) -> Iterator[dict[str, Any]]:
        path = self.sets_dir / f"{code.upper()}.jsonl"
        if not path.is_file():
            return
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    yield json.loads(line)
