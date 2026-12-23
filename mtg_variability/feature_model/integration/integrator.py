"""Feature model integration utilities."""

from __future__ import annotations

from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Attribute,
    Constraint,
    Feature,
    FeatureModel,
    Relation,
)


class FeatureModelIntegrator:
    """Replace template placeholders with generated sub-feature-models.

    Policy (documented because it defines the abstraction):

    * The template is authoritative about mandatory/optional. Observed data
      can only *relax* a mandatory placeholder to optional (when some cards
      lack the property); it never tightens an optional one. This keeps the
      model a superset of the observed configurations. Placeholders of properties
      that no card has are pruned by the builder.
    * Expert annotations (``doc``, ``rule``...) placed on the placeholder are
      preserved on the replacing root.
    """

    def integrate(
        self,
        template_model: FeatureModel,
        variation_model: FeatureModel,
        feature_name: str | None = None,
        missing_observations: int = 0,
    ) -> FeatureModel:
        """Replace a template feature with a generated variation model."""
        variation_root = variation_model.root
        target_name = feature_name or variation_root.name

        if variation_root.name != target_name:
            raise ValueError(
                f"Variation model root '{variation_root.name}' does not match "
                f"target '{target_name}'."
            )

        if (
            not isinstance(missing_observations, int)
            or isinstance(missing_observations, bool)
            or missing_observations < 0
        ):
            raise ValueError("missing_observations must be a non-negative integer.")

        placeholder = template_model.get_feature_by_name(target_name)

        if placeholder is None:
            raise ValueError(
                f"Template does not contain a feature named '{target_name}'."
            )

        self._copy_attributes(placeholder, variation_root)

        if placeholder is template_model.root:
            variation_root.parent = None
            root = variation_root
        else:
            parent = placeholder.parent

            if parent is None:
                raise ValueError(
                    f"Feature '{target_name}' has no parent in the template."
                )

            relation = self._find_parent_relation(parent, placeholder)
            children = list(relation.children)
            children[children.index(placeholder)] = variation_root
            relation.children = children

            if missing_observations > 0:
                relation.card_min = 0

            variation_root.parent = parent
            placeholder.parent = None
            root = template_model.root

        return FeatureModel(
            root,
            [
                *self._get_constraints(template_model),
                *self._get_constraints(variation_model),
            ],
        )

    def prune(self, template_model: FeatureModel, feature_name: str) -> None:
        """Remove a placeholder (and its group if it becomes empty)."""
        feature = template_model.get_feature_by_name(feature_name)

        if feature is None or feature.parent is None:
            raise ValueError(f"Cannot prune feature '{feature_name}'.")

        parent = feature.parent
        relation = self._find_parent_relation(parent, feature)
        relation.children = [c for c in relation.children if c is not feature]

        if not relation.children:
            parent.relations.remove(relation)

        feature.parent = None

    @staticmethod
    def _copy_attributes(source: Feature, target: Feature) -> None:
        existing = {attribute.name for attribute in target.get_attributes()}

        for attribute in source.get_attributes():
            if attribute.name not in existing:
                target.add_attribute(
                    Attribute(attribute.name, default_value=attribute.default_value)
                )

    @staticmethod
    def _find_parent_relation(parent: Feature, child: Feature) -> Relation:
        """Find the relation connecting a parent and child feature."""
        for relation in parent.get_relations():
            if child in relation.children:
                return relation

        raise ValueError(
            f"Could not find the relation containing '{child.name}' "
            f"under '{parent.name}'."
        )

    @staticmethod
    def _get_constraints(model: FeatureModel) -> list[Constraint]:
        return list(model.get_constraints())
