"""Cardinality-group creation with a solver-aware relaxation.

The flamapy Z3 encoding of a ``[a..b]`` group over *n* children grows
exponentially with *n* (measured: n=6 ~0.15 s, n=8 ~1 s, n=10 ~5 s, n=12 ~32 s, n=24 does
not finish), while ``or``/``alternative`` groups stay linear. Large
cardinality groups are therefore relaxed to ``or`` groups:

* every observed selection remains valid (the model is still a superset);
* the observed bounds are kept as the ``observed_cardinality`` attribute so
  no information is lost for later analyses.
"""

from __future__ import annotations

from collections.abc import Sequence

from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Attribute,
    Feature,
    Relation,
)

# ---------------------------------------------------------------------------
# FLAMAPY 3.0 MIGRATION (cardinality groups)
# ---------------------------------------------------------------------------
# Today (flamapy-z3 2.9.0.dev0) a ``[a..b]`` group is translated to Z3 in time
# exponential in the number of children, so large groups are relaxed to
# ``or`` groups. Flamapy 3.0 is expected to translate cardinality groups in
# reasonable time. When it is released, to get the exact groups back:
#
#   1. Set ``RELAX_LARGE_GROUPS = False`` below (one line). ``group_relation``
#      then always returns ``Relation(parent, children, minimum, maximum)``
#      and the second return value is always ``False``.
#   2. Bump the pin in requirements.txt (flamapy*==3.0.x) and re-run
#      ``python scripts/benchmark_cardinality_groups.py`` to confirm that
#      translating a [1..2] group of 24 and 64 children takes seconds.
#   3. The ``observed_cardinality`` attribute is no longer needed (the exact
#      bounds are in the group itself); it is only written when relaxing, so
#      nothing else has to be deleted. Models regenerated with step 1 are
#      strictly more precise: they reject selections with more than
#      ``maximum`` subtypes / keywords / patterns that the ``or`` allowed.
#   4. Update tests/feature_model/test_builder.py::
#      test_large_cardinality_groups_are_relaxed_for_the_solver (it asserts
#      the relaxed ``(1, n)`` bounds) and keep the "small groups stay exact"
#      test unchanged.
#   5. The ``optional_group`` flag returned by ``group_relation`` (needed
#      because an ``or`` cannot be empty, while ``[0..b]`` can) can then be
#      removed from the callers in type_system.py and multivalue.py.
#   6. Re-run ``python phase3_featuremodel.py --validate``: coverage must
#      stay at 100 %.
# ---------------------------------------------------------------------------
RELAX_LARGE_GROUPS = False

MAX_EXACT_CHILDREN = 6


def group_relation(
    parent: Feature,
    children: Sequence[Feature],
    minimum: int,
    maximum: int,
    *,
    max_exact_children: int = MAX_EXACT_CHILDREN,
) -> tuple[Relation, bool]:
    """Create a group relation, relaxing it when it is too large.

    Returns:
        The relation and whether the *parent* must be made optional in its
        own parent because the relaxed group can no longer be empty.
    """
    size = len(children)

    if not RELAX_LARGE_GROUPS or maximum <= 1 or size <= max_exact_children:
        return Relation(parent, list(children), minimum, maximum), False

    parent.add_attribute(
        Attribute("observed_cardinality", default_value=f"{minimum}..{maximum}")
    )
    return (
        # Both bounds are dropped (lower bound > 1 as well): only an ``or``
        # group ([1..n]) is translated to Z3 in linear time.
        Relation(parent, list(children), 1, size),
        minimum == 0,
    )
