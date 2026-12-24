"""Time to translate ``[a..b]`` groups to Z3: our encoding and that of the flamapy plugin.

It justifies ``mtg_variability/feature_model/z3_translation.py``. The time of the
plugin is exponential: sizes over 20 may not finish with ``--plugin``.

    python scripts/benchmark_cardinality_groups.py 6 8 10 12 24
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

from flamapy.metamodels.fm_metamodel.transformations import UVLReader
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_variability.feature_model.z3_translation import to_z3  # noqa: E402


def translate(children: int, group: str = "[1..2]", plugin: bool = False) -> float:
    body = "\n".join(f"\t\t\t\t\tS{i}" for i in range(children))
    uvl = f"features\n\tR\n\t\tmandatory\n\t\t\tG {{abstract}}\n\t\t\t\t{group}\n{body}\n"
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "group.uvl"
        path.write_text(uvl)
        model = UVLReader(str(path)).transform()
    start = time.time()
    FmToZ3(model).transform() if plugin else to_z3(model)
    return time.time() - start


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("sizes", nargs="*", type=int, default=[4, 6, 8, 10],
                     help="Numbers of children to test (default 4 6 8 10).")
    cli.add_argument("--plugin", action="store_true", help="Use the encoding of the flamapy plugin.")
    args = cli.parse_args()
    for size in args.sizes:
        print(f"{size:>4} children  [1..2]: {translate(size, plugin=args.plugin):8.2f} s", flush=True)
