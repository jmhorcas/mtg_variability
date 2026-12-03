"""Settings of the Scryfall data source (``[scryfall]`` in config.toml)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_USER_AGENT = "MTGVariability/1.0 (academic research)"


@dataclass(frozen=True)
class ScryfallOptions:
    """Everything configurable about how cards are fetched and filtered."""

    source: str = "bulk"                       # "bulk" | "api"
    user_agent: str = DEFAULT_USER_AGENT
    contact: str = ""
    bulk_type: str = "default_cards"
    cache_dir: Path = Path("data/scryfall")
    bulk_max_age_hours: float = 24.0
    search_delay: float = 0.5                  # /cards/search: 2 requests/second
    request_delay: float = 0.1                 # other endpoints: 10 requests/second
    include_extras: bool = True
    include_tokens: bool = False
    include_digital: bool = True
    exclude_set_types: tuple[str, ...] = ("token", "memorabilia")
    languages: tuple[str, ...] = ()
    only_sets: tuple[str, ...] = ()            # restrict to these set codes
    limit_sets: int | None = None              # first N sets (quick trial)

    def __post_init__(self) -> None:
        if self.source not in {"bulk", "api"}:
            raise ValueError("scryfall source must be 'bulk' or 'api'")
        if self.search_delay < 0.5:
            raise ValueError("Scryfall limits /cards/search to 2 requests per second (>= 0.5 s)")
        if self.request_delay < 0.1:
            raise ValueError("Scryfall limits other endpoints to 10 requests per second (>= 0.1 s)")

    @property
    def full_user_agent(self) -> str:
        """User-Agent sent with every request (Scryfall blocks generic ones)."""
        return f"{self.user_agent} {self.contact}".strip() if self.contact else self.user_agent

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any], base_dir: Path | None = None, **overrides: Any) -> ScryfallOptions:
        base = Path(base_dir) if base_dir else Path(".")
        known = {
            "source": values.get("source", "bulk"),
            "user_agent": values.get("user_agent", DEFAULT_USER_AGENT),
            "contact": values.get("contact", ""),
            "bulk_type": values.get("bulk_type", "default_cards"),
            "cache_dir": base / values.get("cache_dir", "data/scryfall"),
            "bulk_max_age_hours": float(values.get("bulk_max_age_hours", 24)),
            "search_delay": float(values.get("search_delay_seconds", 0.5)),
            "request_delay": float(values.get("request_delay_seconds", 0.1)),
            "include_extras": bool(values.get("include_extras", True)),
            "include_tokens": bool(values.get("include_tokens", False)),
            "include_digital": bool(values.get("include_digital", True)),
            "exclude_set_types": tuple(values.get("exclude_set_types", ("token", "memorabilia"))),
            "languages": tuple(values.get("languages", ())),
        }
        known.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**known)
