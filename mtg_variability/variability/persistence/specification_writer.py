
"""JSON persistence for variability specifications."""

import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any, Final

from mtg_variability.variability.models import VariabilitySpecification


def compact(value: Any) -> Any:
    """Recursively drop ``None`` values and empty containers.

    Empty ``metadata``, ``child_points``, ``examples`` or null statistics add
    noise to the specification without carrying information. Consumers must
    therefore treat every optional key as absent-by-default.
    """
    if isinstance(value, dict):
        compacted = {key: compact(item) for key, item in value.items()}
        return {
            key: item
            for key, item in compacted.items()
            if item is not None and item != {} and item != []
        }

    if isinstance(value, (list, tuple)):
        return [compact(item) for item in value]

    return value


class JSONSpecificationWriter:
    """Persist variability specifications as deterministic, compact JSON."""

    SCHEMA_VERSION: Final[int] = 1

    def write(
        self,
        specification: VariabilitySpecification,
        path: Path,
    ) -> Path:
        """Write a specification to a JSON file and return its path.

        The output is written atomically: if serialization or writing fails,
        an existing destination file is left untouched.
        """
        if not isinstance(specification, VariabilitySpecification):
            raise TypeError(
                "specification must be a VariabilitySpecification instance."
            )

        destination = Path(path)

        data = asdict(specification)
        # ``variation_points`` is a required key: keep it even when empty.
        points = [compact(point) for point in data.pop("variation_points")]

        payload = {
            "schema_version": self.SCHEMA_VERSION,
            **compact(data),
            "variation_points": points,
        }

        destination.parent.mkdir(parents=True, exist_ok=True)

        temporary_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=destination.parent,
                prefix=f".{destination.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)

                json.dump(
                    payload,
                    temporary_file,
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                    allow_nan=False,
                )
                temporary_file.write("\n")
                temporary_file.flush()
                os.fsync(temporary_file.fileno())

            os.replace(temporary_path, destination)

            return destination

        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
