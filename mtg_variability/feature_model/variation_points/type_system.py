
"""MTG type-system feature model builder."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Attribute,
    Feature,
    FeatureModel,
    Relation,
)

from mtg_variability.feature_model.variation_points.base import (
    VariationPoint,
    VariationPointBuilder,
    get_statistics,
    validate_feature_name,
)


from mtg_variability.feature_model.variation_points.cardinality import group_relation


class TypeVariationPointBuilder(VariationPointBuilder):
    """Build the MTG type hierarchy, associating subtypes with card types."""

    ROOT_NAME = "Type Line"
    SHARED_SUBTYPE_RULES = {"spell": "205.3k"}
    SUPERTYPES_NAME = "Supertypes"
    CARD_TYPES_NAME = "Card Types"

    def supports(self, variation_point: VariationPoint) -> bool:
        """Check whether the variation point represents the MTG type system."""
        name = variation_point.get("name")
        return isinstance(name, str) and name.strip().lower() in {
            "type",
            "type line",
        }

    def build(self, variation_point: VariationPoint) -> FeatureModel:
        """Build the Type feature model from its hierarchical specification."""
        children = variation_point.get("child_points", [])

        points = {
            self._normalise_key(self._get_name(point)): point
            for point in children
        }

        supertypes = points.get("supertypes")
        card_types = points.get("card_types")
        subtypes = points.get("subtypes")

        if card_types is None:
            raise ValueError("Type requires card_types.")

        root = Feature(self.ROOT_NAME, is_abstract=True)
        self._used_names = {self.ROOT_NAME, self.SUPERTYPES_NAME, self.CARD_TYPES_NAME}

        self._annotate(root, "Card type line: supertypes, card types and subtypes.", "205")

        # An expansion may print no supertype at all (nothing to model).
        if supertypes is not None and supertypes.get("variants"):
            supertypes_group = self._build_value_group(supertypes, "Supertypes")
            self._annotate(supertypes_group, "Supertypes appear before the card types.", "205.4")
            root.add_relation(Relation(root, [supertypes_group], 0, 1))

        card_types_group, card_type_features = self._build_card_types(card_types)

        self._annotate(card_types_group, "Card types define the main rules of an object.", "205.2")
        root.add_relation(Relation(root, [card_types_group], 1, 1))

        if subtypes is not None:
            self._attach_subtypes(root, card_type_features, subtypes)

        return FeatureModel(root)

    _used_names: set[str]

    @staticmethod
    def _annotate(feature: Feature, doc: str, rule: str) -> None:
        # ``doc`` is filled later from the Comprehensive Rules text.
        feature.add_attribute(Attribute("rule", default_value=rule))

    def _unique(self, name: str, owner: str) -> str:
        """Make a subtype name globally unique (UVL names are global)."""
        candidate = name if name not in self._used_names else f"{name} ({owner})"
        self._used_names.add(candidate)
        return candidate

    def _build_card_types(
        self,
        variation_point: Mapping[str, Any],
    ) -> tuple[Feature, dict[str, Feature]]:
        """Build the Card Types group and its selectable card types."""
        group = Feature(self.CARD_TYPES_NAME, is_abstract=True)
        variants = self._get_variants(variation_point)

        features: dict[str, Feature] = {}
        children: list[Feature] = []

        for variant in variants:
            name = validate_feature_name(variant.get("name"))
            key = name.casefold()

            if key in features:
                raise ValueError(f"Duplicate card type '{name}'.")

            feature = Feature(self._unique(name, "Card Type"))
            features[key] = feature
            children.append(feature)

        minimum, maximum = self._get_cardinality(variation_point)

        relation, _ = group_relation(group, children, minimum, maximum)
        group.add_relation(relation)

        return group, features

    def _attach_subtypes(
        self,
        root: Feature,
        card_type_features: Mapping[str, Feature],
        subtypes_container: Mapping[str, Any],
    ) -> None:
        """Attach each subtype group to its corresponding card type."""
        subtype_points = subtypes_container.get("child_points")

        if not isinstance(subtype_points, list):
            raise ValueError(
                "The subtypes container must contain child_points."
            )

        for subtype_point in subtype_points:
            if not isinstance(subtype_point, Mapping):
                raise ValueError("Subtype points must be JSON objects.")

            source_name = self._get_name(subtype_point)

            if not source_name.startswith("subtypes:"):
                raise ValueError(
                    f"Unexpected subtype point name '{source_name}'."
                )

            card_type_name = source_name.split(":", maxsplit=1)[1].casefold()

            card_type = card_type_features.get(card_type_name)

            variants = self._get_variants(subtype_point)

            if not variants:
                continue

            # Some subtype lists are shared by several card types (rule
            # 205.3k: "spell types" of instants and sorceries). They have no
            # single owner: the group hangs from the type line and a
            # constraint (see constraints.rules) ties it to its card types.
            owner = card_type if card_type is not None else root

            # Creature subtypes are also valid for kindreds (rule 205.3m):
            # when the expansion has kindred/tribal cards the group cannot
            # belong to Creature alone.
            if card_type_name == "creature" and (
                "kindred" in card_type_features or "tribal" in card_type_features
            ):
                owner = root
            label = card_type.name if card_type else card_type_name.title()
            group_name = f"{label} subtypes"
            group = Feature(group_name, is_abstract=True)

            subtype_features = [
                Feature(self._unique(validate_feature_name(variant.get("name")), label))
                for variant in variants
            ]
            self._annotate(
                group, f"Subtypes of {label}.", self.SHARED_SUBTYPE_RULES.get(card_type_name, "205.3")
            )

            minimum, maximum = self._get_cardinality(subtype_point)

            relation, optional_group = group_relation(
                group, subtype_features, minimum, maximum
            )
            group.add_relation(relation)

            missing = self._get_missing_observations(subtype_point)
            # A group hanging from the type line (shared subtypes) applies only
            # to some cards: it is always optional.
            group_minimum = (
                0 if missing > 0 or optional_group or owner is root else 1
            )

            owner.add_relation(Relation(owner, [group], group_minimum, 1))

    def _build_value_group(
        self,
        variation_point: Mapping[str, Any],
        group_name: str,
    ) -> Feature:
        """Build a multivalued group such as Supertypes."""
        group = Feature(group_name, is_abstract=True)
        variants = self._get_variants(variation_point)

        children = [
            Feature(self._unique(validate_feature_name(variant.get("name")), group_name))
            for variant in variants
        ]

        minimum, maximum = self._get_cardinality(variation_point)

        relation, _ = group_relation(group, children, minimum, maximum)
        group.add_relation(relation)

        return group

    @staticmethod
    def _get_variants(
        variation_point: Mapping[str, Any],
    ) -> list[Mapping[str, Any]]:
        """Retrieve and validate variation point variants."""
        variants = variation_point.get("variants")

        if not isinstance(variants, list):
            raise ValueError(
                f"Variation point '{variation_point.get('name')}' "
                "must contain a variants list."
            )

        if not all(isinstance(variant, Mapping) for variant in variants):
            raise ValueError("All variants must be JSON objects.")

        return variants

    @staticmethod
    def _get_cardinality(
        variation_point: Mapping[str, Any],
    ) -> tuple[int, int]:
        """Return the minimum and maximum selection cardinalities."""
        statistics = get_statistics(variation_point)

        minimum = statistics.get("minimum_cardinality")
        maximum = statistics.get("maximum_cardinality")

        if (
            not isinstance(minimum, int)
            or isinstance(minimum, bool)
            or not isinstance(maximum, int)
            or isinstance(maximum, bool)
        ):
            raise ValueError(
                f"Missing cardinality statistics for "
                f"'{variation_point.get('name')}'."
            )

        if minimum < 0 or maximum < minimum:
            raise ValueError(
                f"Invalid cardinality [{minimum}..{maximum}] for "
                f"'{variation_point.get('name')}'."
            )

        if maximum > len(TypeVariationPointBuilder._get_variants(variation_point)):
            raise ValueError(
                f"Maximum cardinality exceeds the number of variants in "
                f"'{variation_point.get('name')}'."
            )

        return minimum, maximum

    @staticmethod
    def _get_missing_observations(
        variation_point: Mapping[str, Any],
    ) -> int:
        """Validate and return missing observations."""
        missing = variation_point.get("missing_observations", 0)

        if (
            not isinstance(missing, int)
            or isinstance(missing, bool)
            or missing < 0
        ):
            raise ValueError(
                f"Invalid missing_observations in "
                f"'{variation_point.get('name')}'."
            )

        return missing

    @staticmethod
    def _get_name(variation_point: Mapping[str, Any]) -> str:
        """Return a validated variation point name."""
        return validate_feature_name(variation_point.get("name"))

    @staticmethod
    def _normalise_key(name: str) -> str:
        """Normalize a semantic feature name for specification lookup."""
        return "_".join(name.strip().casefold().split())
