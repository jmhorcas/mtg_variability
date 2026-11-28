"""Measure how long flamapy-z3 takes to translate ``[a..b]`` groups.

Used to decide ``RELAX_LARGE_GROUPS`` in
``mtg_variability/feature_model/variation_points/cardinality.py``.

    python scripts/benchmark_cardinality_groups.py 6 8 10 12 24
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

from flamapy.metamodels.fm_metamodel.transformations import UVLReader
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3


def translate(children: int, group: str = "[1..2]") -> float:
    body = "\n".join(f"\t\t\t\t\tS{i}" for i in range(children))
    uvl = f"features\n\tR\n\t\tmandatory\n\t\t\tG {{abstract}}\n\t\t\t\t{group}\n{body}\n"
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "group.uvl"
        path.write_text(uvl)
        model = UVLReader(str(path)).transform()
    start = time.time()
    FmToZ3(model).transform()
    return time.time() - start


if __name__ == "__main__":
    sizes = [int(a) for a in sys.argv[1:]] or [4, 6, 8, 10]
    for size in sizes:
        print(f"{size:>4} children  [1..2]: {translate(size):8.2f} s", flush=True)
