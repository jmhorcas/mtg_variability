"""Check our configuration counter against a BDD, on complete models.

A BDD only knows Boolean variables, so both sides count the Boolean part of the model:
the tree, the group cardinalities and the Boolean constraints, with one value per number.
The arithmetic constraints are checked against Z3 on small models (see the tests).

The BDD is built here because the flamapy plugin writes one clause per forbidden
combination of a ``[a..b]`` group, which is impossible with hundreds of children. We
count the selected children instead, whose BDD is small.

    python scripts/check_count_with_bdd.py                     # models of config.toml
    python scripts/check_count_with_bdd.py some/folder/*.uvl
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

from dd.autoref import BDD
from flamapy.core.models.ast import ASTOperation
from flamapy.metamodels.fm_metamodel.models.feature_model import Feature, FeatureModel
from flamapy.metamodels.fm_metamodel.transformations import UVLReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_variability.analysis.exact_counting import ExactCounter  # noqa: E402
from mtg_variability.config import PipelineConfig  # noqa: E402

_OPERATIONS = {
    ASTOperation.AND: lambda a, b: a & b,
    ASTOperation.OR: lambda a, b: a | b,
    ASTOperation.IMPLIES: lambda a, b: ~a | b,
    ASTOperation.EQUIVALENCE: lambda a, b: ~(a ^ b),
}


class _BooleanPart(ExactCounter):
    """Our counter with a single value for every number."""

    def _values(self, name: str):
        return (0,)


def bdd_count(model: FeatureModel) -> tuple[int, int]:
    """(configurations, nodes) of the BDD of the tree and the Boolean constraints."""
    order: list[Feature] = []

    def visit(feature: Feature) -> None:
        order.append(feature)
        for child in feature.get_children():
            visit(child)

    visit(model.root)
    names = {feature.name: f"v{i}" for i, feature in enumerate(order)}
    bdd = BDD()
    bdd.configure(reordering=False)
    bdd.declare(*names.values())

    def subtree(feature: Feature):
        """BDDs of the subtree when its root is selected and when it is not."""
        selected, absent = bdd.var(names[feature.name]), ~bdd.var(names[feature.name])
        for relation in reversed(feature.get_relations()):
            highest = min(relation.card_max, len(relation.children))
            exactly = [bdd.true] + [bdd.false] * highest      # exactly[k]: k children selected
            nothing = bdd.true
            for child in reversed(relation.children):
                chosen, unchosen = subtree(child)
                nothing &= unchosen
                for k in range(highest, 0, -1):
                    exactly[k] = (exactly[k] & unchosen) | (exactly[k - 1] & chosen)
                exactly[0] &= unchosen
            allowed = bdd.false
            for k in range(relation.card_min, highest + 1):
                allowed |= exactly[k]
            selected &= allowed
            absent &= nothing
        return selected, absent

    def formula(node):
        if node.data is ASTOperation.NOT:
            return ~formula(node.left)
        if node.data in _OPERATIONS:
            return _OPERATIONS[node.data](formula(node.left), formula(node.right))
        return bdd.var(names[node.data])

    root = subtree(model.root)[0]
    for constraint in model.get_logical_constraints():
        root &= formula(constraint.ast.root)
    return bdd.count(root, len(names)), len(root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*", type=Path, help="UVL files (default: those of config.toml).")
    args = parser.parse_args()
    paths = args.models or sorted(PipelineConfig.from_toml(ROOT / "config.toml").uvl_output_dir.glob("*.uvl"))
    sys.setrecursionlimit(100_000)

    different = 0
    for path in paths:
        model = UVLReader(str(path)).transform()
        start = time.perf_counter()
        expected, nodes = bdd_count(model)
        seconds = time.perf_counter() - start
        model.ctcs = list(model.get_logical_constraints())
        same = _BooleanPart(model).count() == expected
        different += not same
        print(f"{path.stem}: 10^{math.log10(expected):.2f}, BDD of {nodes:,} nodes in {seconds:.1f} s: "
              f"{'same count' if same else 'DIFFERENT COUNT'}", flush=True)
    print(f"{len(paths) - different} of {len(paths)} models agree")
    return 1 if different else 0


if __name__ == "__main__":
    raise SystemExit(main())
