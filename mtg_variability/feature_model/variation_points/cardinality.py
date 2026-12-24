"""Cardinality-group creation, with an optional solver-aware relaxation.

Groups keep their exact observed cardinality ``[a..b]``. The flamapy Z3 plugin
encodes such a group in time exponential in its children (24 do not finish), so
this project translates them itself (:mod:`z3_translation`), in ~0.01 s for 64
children (``scripts/benchmark_cardinality_groups.py`` compares both). To analyse the
UVL files with another tool that has the same problem, set
``RELAX_LARGE_GROUPS = True``: large groups become ``or`` groups, where

* every observed selection remains valid (the model is still a superset);
* the observed bounds are kept as the ``observed_cardinality`` attribute.

The relaxation inflates the configuration space by many orders of magnitude.
"""

from __future__ import annotations

from collections.abc import Sequence

from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Attribute,
    Feature,
    Relation,
)

# True only for external tools with an exponential encoding (see above).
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
