"""HTTP client for the Scryfall API.

Follows https://scryfall.com/docs/api/rate-limits :

* a descriptive ``User-Agent`` and an ``Accept`` header on every request
  (generic library defaults get blocked);
* at most 2 requests/second to ``/cards/search`` and 10/second elsewhere;
* HTTP 429 means a 30 s lock-out: it is honoured (never ignored), then retried;
* files on ``*.scryfall.io`` (bulk data) have no rate limit.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from mtg_variability.extraction.scryfall.options import ScryfallOptions

logger = logging.getLogger(__name__)

API = "https://api.scryfall.com"
ACCEPT = "application/json;q=0.9,*/*;q=0.8"
LOCKOUT_SECONDS = 30.0


class ScryfallError(RuntimeError):
    """The API answered with an error object."""

    def __init__(self, status: int, details: str) -> None:
        super().__init__(f"Scryfall error {status}: {details}")
        self.status = status


class ScryfallNotFound(ScryfallError):
    """HTTP 404 (e.g. a search without results)."""


class ScryfallClient:
    """Rate-limited, retrying client (session and clock are injectable)."""

    def __init__(
        self,
        options: ScryfallOptions,
        session: Any = None,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        retries: int = 5,
    ) -> None:
        if session is None:
            import requests

            session = requests.Session()
        session.headers.update({"User-Agent": options.full_user_agent, "Accept": ACCEPT})
        self._session = session
        self._options = options
        self._sleep, self._clock, self._retries = sleep, clock, retries
        self._last: dict[str, float] = {}

    # -- throttling ------------------------------------------------------
    def _throttle(self, kind: str) -> None:
        delay = self._options.search_delay if kind == "search" else self._options.request_delay
        wait = self._last.get(kind, float("-inf")) + delay - self._clock()
        if wait > 0:
            self._sleep(wait)
        self._last[kind] = self._clock()

    @staticmethod
    def _kind(url: str) -> str:
        return "search" if urlparse(url).path.startswith("/cards/search") else "other"

    # -- requests --------------------------------------------------------
    def get(self, url: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """GET a JSON object, retrying on 429 / 5xx / network errors."""
        for attempt in range(1, self._retries + 1):
            self._throttle(self._kind(url))
            try:
                response = self._session.get(url, params=params, timeout=60)
            except Exception as error:  # noqa: BLE001 - network failure
                self._backoff(attempt, f"network error {error!r}")
                continue

            status = response.status_code
            if status == 429:
                wait = max(LOCKOUT_SECONDS, float(response.headers.get("Retry-After", 0) or 0))
                logger.warning("HTTP 429 from Scryfall: waiting %.0f s as requested", wait)
                self._sleep(wait)
                continue
            if status >= 500:
                self._backoff(attempt, f"HTTP {status}")
                continue
            if status == 404:
                raise ScryfallNotFound(status, self._details(response))
            if status >= 400:
                raise ScryfallError(status, self._details(response))
            return response.json()

        raise ScryfallError(0, f"{url} failed after {self._retries} attempts")

    def _backoff(self, attempt: int, reason: str) -> None:
        wait = 2.0**attempt
        logger.warning("Scryfall request failed (%s); retrying in %.0f s", reason, wait)
        self._sleep(wait)

    @staticmethod
    def _details(response: Any) -> str:
        try:
            return str(response.json().get("details", response.text))
        except Exception:  # noqa: BLE001
            return str(getattr(response, "text", ""))

    def paginate(self, url: str, params: Mapping[str, Any] | None = None) -> Iterator[dict[str, Any]]:
        """Yield every item of a list object, following ``next_page``."""
        page = self.get(url, params)
        while True:
            yield from page.get("data", [])
            if not page.get("has_more") or not page.get("next_page"):
                return
            page = self.get(page["next_page"])        # next_page already carries the query

    def download(self, url: str, destination: Path, chunk_size: int = 1 << 20) -> Path:
        """Stream a file (bulk data, hosted on scryfall.io without rate limit)."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".part")
        response = self._session.get(url, stream=True, timeout=120)
        if response.status_code >= 400:
            raise ScryfallError(response.status_code, f"download of {url} failed")
        try:
            total, reported = int(response.headers.get("Content-Length", 0) or 0), 0
            with temporary.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=chunk_size):
                    handle.write(chunk)
                    # bytes received, as in Content-Length: the content may be compressed
                    received = response.raw.tell() if total else 0
                    if total and 100 * received // total >= reported + 10:
                        reported = 100 * received // total
                        logger.info("Downloading: %d of %d MB (%d%%)", received >> 20, total >> 20, reported)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
        return destination
