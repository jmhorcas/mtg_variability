"""Which variation points go into the feature models (``[feature_model]``).

Precedence: command line > ``[feature_model]`` in config.toml > defaults.
Phase 3 stores what it used (``reports/phase3_settings.json``) and Phase 4 reads
it, so the cumulative models of the analysis are built exactly like the models.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CATEGORIES = ("functional",)
SETTINGS_FILE = "phase3_settings.json"


@dataclass(frozen=True)
class FeatureModelSettings:
    included_categories: tuple[str, ...] = DEFAULT_CATEGORIES
    exclude_features: tuple[str, ...] = ()

    @classmethod
    def resolve(
        cls,
        config,
        categories: Sequence[str] | None = None,
        exclude: Iterable[str] | None = None,
    ) -> FeatureModelSettings:
        section = getattr(config, "feature_model", {}) or {}
        return cls(
            tuple(categories) if categories else tuple(section.get("include_categories", DEFAULT_CATEGORIES)),
            tuple(exclude) if exclude is not None else tuple(section.get("exclude_features", ())),
        )

    @classmethod
    def from_report(cls, config) -> FeatureModelSettings:
        """Settings used by the last Phase 3 run (falls back to config.toml)."""
        path = Path(config.reports_dir) / SETTINGS_FILE
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(tuple(data["included_categories"]), tuple(data["exclude_features"]))
        return cls.resolve(config)

    def save(self, config) -> None:
        path = Path(config.reports_dir) / SETTINGS_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"included_categories": list(self.included_categories),
                                    "exclude_features": list(self.exclude_features)}, indent=2), encoding="utf-8")
