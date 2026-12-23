"""Numeric characteristic that may also take symbolic values (loyalty ``X``).

Same shape as power/toughness: an abstract feature with an *alternative* between
the Integer (``<name> value``, with halves and outliers handled by the numeric
builder) and one feature per symbolic value (``Loyalty X``). When the data has no
symbolic value the plain numeric builder is used instead (a single Integer).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Attribute,
    Feature,
    FeatureModel,
    Relation,
)

from mtg_variability.feature_model import naming, uvl_text
from mtg_variability.feature_model.outliers import OutlierPolicy
from mtg_variability.feature_model.variation_points.numeric import (
    NumericVariationPointBuilder,
)

VariationPoint = Mapping[str, Any]


class SymbolicNumberVariationPointBuilder:
    def __init__(self, outlier_policy: OutlierPolicy | None = None) -> None:
        self._outlier_policy = outlier_policy

    def supports(self, variation_point: VariationPoint) -> bool:
        statistics = variation_point.get("statistics")
        return (
            not variation_point.get("child_points")
            and isinstance(statistics, Mapping)
            and bool(statistics.get("special_values"))
        )

    def build(self, variation_point: VariationPoint) -> FeatureModel:
        name = str(variation_point["name"])
        statistics = dict(variation_point["statistics"])
        specials = list(statistics.pop("special_values"))

        root = Feature(name, is_abstract=True)
        alternatives: list[Feature] = []
        constraints = []

        if statistics.get("numeric_minimum") is not None:
            numeric = NumericVariationPointBuilder(self._outlier_policy).build(
                {**variation_point, "name": f"{name} value", "statistics": statistics}
            )
            alternatives.append(numeric.root)
            constraints.extend(numeric.get_constraints())

        for raw in specials:
            feature = Feature(naming.special_value_name(name, str(raw)))
            feature.add_attribute(Attribute("value", default_value=uvl_text.ascii_text(str(raw))))
            alternatives.append(feature)

        root.add_relation(Relation(root, alternatives, 1, 1))
        return FeatureModel(root, constraints)
