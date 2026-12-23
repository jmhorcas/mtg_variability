
"""Numeric variation-point feature model builder."""

from __future__ import annotations

from collections.abc import Mapping

from flamapy.core.models.ast import AST, ASTOperation, Node, NodeType
from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Attribute,
    Constraint,
    Feature,
    Relation,
    FeatureModel,
    FeatureType,
)

from mtg_variability.feature_model.outliers import OutlierPolicy
from mtg_variability.variability.numbers import split_number
from mtg_variability.feature_model.variation_points.base import (
    VariationPoint,
    validate_feature_name,
    get_statistics,
)


class NumericVariationPointBuilder:
    """Build feature models for numeric variation points.

    Without outliers the result is one Integer feature with bounds. When the
    ``outlier_policy`` reports outliers the feature becomes an abstract group
    with an *alternative* between ``<name> Standard`` (regular range) and
    ``<name> Outlier`` (exactly the far-away values observed), so extreme cards
    widen neither the regular range nor the configuration space.
    """

    STANDARD_SUFFIX = " Standard"
    OUTLIER_SUFFIX = " Outlier"

    def __init__(self, outlier_policy: OutlierPolicy | None = None) -> None:
        self._outlier_policy = outlier_policy

    def supports(self, variation_point: VariationPoint) -> bool:
        """Return whether the variation point is numeric."""
        statistics = variation_point.get("statistics")

        return (
            not variation_point.get("child_points")
            and isinstance(statistics, Mapping)
            and statistics.get("numeric_minimum") is not None
            and statistics.get("numeric_maximum") is not None
        )

    def build(self, variation_point: VariationPoint) -> FeatureModel:
        """Build an independent feature model for a numeric property."""
        if variation_point.get("child_points"):
            raise ValueError(
                f"Numeric variation point "
                f"{variation_point.get('name')!r} cannot contain child points"
            )

        statistics = get_statistics(variation_point)

        minimum = statistics.get("numeric_minimum")
        maximum = statistics.get("numeric_maximum")

        feature_name = validate_feature_name(variation_point["name"])

        half = bool(statistics.get("half_values"))
        split = self._split(variation_point)

        if split is None:
            feature = self._integer(feature_name, half)
            constraints = self._build_bounds(feature_name, minimum, maximum)
            return FeatureModel(feature, constraints)

        root = Feature(feature_name, is_abstract=True)
        standard = self._integer(feature_name + self.STANDARD_SUFFIX, half)
        outlier = self._integer(feature_name + self.OUTLIER_SUFFIX, half)
        outlier.add_attribute(Attribute("outlier", default_value=True))
        outlier.add_attribute(
            Attribute(
                "core_range",
                default_value=f"{split.core_minimum}..{split.core_maximum}",
            )
        )
        root.add_relation(Relation(root, [standard, outlier], 1, 1))

        constraints = [
            *self._build_bounds(
                standard.name, split.core_minimum, split.core_maximum
            ),
            self._build_values(outlier.name, split.outliers),
        ]
        return FeatureModel(root, constraints)

    def _split(self, variation_point: VariationPoint):
        """Outlier split computed from the observed value frequencies."""
        if self._outlier_policy is None:
            return None

        weights: dict[int, int] = {}
        for variant in variation_point.get("variants", []):
            try:
                parsed = split_number(str(variant.get("name")))
            except ValueError:
                continue
            if parsed is not None:
                weights[parsed.integer] = max(
                    weights.get(parsed.integer, 0),
                    int(variant.get("occurrences", 0)),
                )

        return self._outlier_policy.split(weights) if weights else None

    @staticmethod
    def _integer(name: str, half: bool) -> Feature:
        feature = Feature(name, feature_type=FeatureType.INTEGER)
        if half:
            child = Feature(f"{name} Half")
            child.add_attribute(
                Attribute(
                    "doc", default_value=f"Adds one half to {name} (x.5)."
                )
            )
            feature.add_relation(Relation(feature, [child], 0, 1))
        return feature


    @staticmethod
    def _build_bounds(
        feature_name: str,
        minimum: object,
        maximum: object,
    ) -> list[Constraint]:
        """Build the lower and upper bound constraint for a feature."""
        if (
            isinstance(minimum, bool)
            or not isinstance(minimum, int)
            or isinstance(maximum, bool)
            or not isinstance(maximum, int)
            or minimum > maximum
        ):
            raise ValueError(
                f"Invalid numeric bounds for {feature_name!r}: "
                f"[{minimum!r}, {maximum!r}]"
            )

        lower_bound = AST.create_binary_operation(
            NumericVariationPointBuilder._ast_operation("GREATER_EQUALS"),
            Node(feature_name, node_type=NodeType.FEATURE),
            Node(minimum, node_type=NodeType.LITERAL),
        )

        upper_bound = AST.create_binary_operation(
            NumericVariationPointBuilder._ast_operation("LOWER_EQUALS"),
            Node(feature_name, node_type=NodeType.FEATURE),
            Node(maximum, node_type=NodeType.LITERAL),
        )

        both = AST.create_binary_operation(
            NumericVariationPointBuilder._ast_operation("AND"),
            lower_bound.root,
            upper_bound.root,
        )

        # The bounds only hold when the feature is selected: an Integer
        # feature that is deselected (alternative, optional parent) has no
        # value and must not violate a positive lower bound.
        bounds = AST.create_binary_operation(
            NumericVariationPointBuilder._ast_operation("IMPLIES"),
            Node(feature_name, node_type=NodeType.FEATURE),
            both.root,
        )

        return [Constraint(f"{feature_name}_bounds", bounds)]

    @staticmethod
    def _build_values(feature_name: str, values: tuple[int, ...]) -> Constraint:
        """``F => (F == v1 | F == v2 ...)``: only the listed values are valid."""
        operation = NumericVariationPointBuilder._ast_operation
        allowed = None
        for value in values:
            equals = AST.create_binary_operation(
                operation("EQUALS"),
                Node(feature_name, node_type=NodeType.FEATURE),
                Node(value, node_type=NodeType.LITERAL),
            ).root
            allowed = equals if allowed is None else AST.create_binary_operation(
                operation("OR"), allowed, equals
            ).root

        return Constraint(
            f"{feature_name}_values",
            AST.create_binary_operation(
                operation("IMPLIES"), Node(feature_name, node_type=NodeType.FEATURE), allowed
            ),
        )

    @staticmethod
    def _ast_operation(*names: str) -> ASTOperation:
        """Resolve an AST operation using the available Flamapy enum names."""
        for name in names:
            operation = getattr(ASTOperation, name, None)
            if operation is not None:
                return operation

        raise ValueError(
            "None of the expected AST operations are available: "
            f"{', '.join(names)}"
        )
