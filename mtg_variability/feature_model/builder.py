"""Feature model builder for Phase 3."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from typing import Any

from flamapy.metamodels.fm_metamodel.models.feature_model import (
    Attribute,
    Feature,
    FeatureModel,
)

from mtg_variability.feature_model import naming, uvl_text
from mtg_variability.feature_model.constraints.ast_helpers import feature_names
from mtg_variability.feature_model.constraints import (
    ConstraintRule,
    default_rules,
)
from mtg_variability.feature_model.constraints.rules import (
    abilities_per_card_constraints,
    card_type_constraints,
    characteristic_constraints,
)
from mtg_variability.feature_model.documentation import (
    RuleDocumenter,
    strip_attributes,
)
from mtg_variability.feature_model.outliers import (
    GapOutlierPolicy,
    OutlierPolicy,
    default_outlier_policy,
)
from mtg_variability.feature_model.integration.integrator import (
    FeatureModelIntegrator,
)
from mtg_variability.feature_model.variation_points import (
    CategoricalVariationPointBuilder,
    MultivalueVariationPointBuilder,
    NumericVariationPointBuilder,
    PowerToughnessVariationPointBuilder,
    StructuralVariationPointBuilder,
    SymbolicNumberVariationPointBuilder,
    TypeVariationPointBuilder,
)

VariationPoint = Mapping[str, Any]

DEFAULT_CATEGORIES = ("functional",)
COLOR_POINTS = ("colors", "color_identity", "color_indicator")


class FeatureModelBuilder:
    """Build one feature model from a template and a specification.

    Pipeline (Template Method):

    1. Select the variation points whose category is included.
    2. Rename them to UVL feature names (see :mod:`naming`).
    3. Build each sub-feature-model with the first strategy that supports it.
    4. Integrate it into a copy of the template, replacing the placeholder.
    5. Prune placeholders of excluded categories and of characteristics that no
       card of the expansion has.
    6. Derive cross-tree constraints with the :class:`ConstraintRule` set, and the
       limits of abilities and patterns per card from the observed maxima, and the
       combinations of card types, and their characteristics, from the observed ones.
    """

    def __init__(
        self,
        template_model: FeatureModel,
        *,
        integrator: FeatureModelIntegrator | None = None,
        builders: Sequence[Any] | None = None,
        rules: Iterable[ConstraintRule] | None = None,
        included_categories: Iterable[str] = DEFAULT_CATEGORIES,
        documenter: RuleDocumenter | None = None,
        outlier_policy: OutlierPolicy | None = None,
        strip: Iterable[str] = (),
        exclude_features: Iterable[str] = (),
    ) -> None:
        self._template_model = template_model
        self._integrator = integrator or FeatureModelIntegrator()
        self._builders = tuple(
            builders
            if builders is not None
            else self._default_builders(
                default_outlier_policy() if outlier_policy is None else outlier_policy
            )
        )
        self._power_toughness = PowerToughnessVariationPointBuilder(
            default_outlier_policy() if outlier_policy is None else outlier_policy
        )
        self._rules = tuple(rules if rules is not None else default_rules())
        self._included = frozenset(included_categories)
        self._documenter = documenter
        self._strip = tuple(strip)
        self._exclude = tuple(dict.fromkeys(exclude_features))
        self.unmatched_exclusions: set[str] = set(self._exclude)

    @staticmethod
    def _default_builders(outlier_policy: OutlierPolicy) -> tuple[Any, ...]:
        multivalue = MultivalueVariationPointBuilder(NumericVariationPointBuilder(GapOutlierPolicy()))
        structural = StructuralVariationPointBuilder(
            child_builders=(
                NumericVariationPointBuilder(outlier_policy),
                multivalue,
                CategoricalVariationPointBuilder(),
            )
        )
        # Nested hierarchies (text rules: category -> pattern groups).
        structural.register_builder(structural)

        return (
            TypeVariationPointBuilder(),
            structural,
            multivalue,
            SymbolicNumberVariationPointBuilder(outlier_policy),   # before Numeric: it also has numbers
            NumericVariationPointBuilder(outlier_policy),
            CategoricalVariationPointBuilder(),
        )

    def build(self, specification: Mapping[str, Any]) -> FeatureModel:
        """Build the feature model of an expansion specification."""
        points = specification.get("variation_points")

        if not isinstance(points, list):
            raise ValueError("Specification must contain variation_points.")

        model = deepcopy(self._template_model)
        self._current_names = []
        by_name = {p.get("name"): p for p in points}

        selected, excluded = self._partition(points)
        skipped = set(self._exclude)
        # Excluded top-level points are not even built.
        combined = [
            p for p in self._combine_power_toughness(selected)
            if naming.top_level_name(str(p.get("name"))) not in skipped
        ]

        for point in combined:
            model = self._integrate(model, point)

        for source_name in excluded:
            self._prune(model, naming.top_level_name(source_name))
        self._prune_unobserved(model, {naming.top_level_name(str(p["name"])) for p in combined})

        self._flag_non_gameplay(model)
        if self._included <= {"functional"}:
            self._prune_non_gameplay(model)

        self._apply_exclusions(model)
        model.ctcs.extend(self._derive_constraints(model))
        limits = (by_name.get("text_rules") or {}).get("statistics") or {}
        model.ctcs.extend(abilities_per_card_constraints(
            model, limits.get("maximum_abilities"), limits.get("maximum_patterns")
        ))
        card_types = self._card_type_statistics(by_name.get("type"))
        model.ctcs.extend(card_type_constraints(model, card_types.get("combinations")))
        model.ctcs.extend(characteristic_constraints(model, card_types.get("combinations"), {
            naming.text_point_name(name): having
            for name, having in sorted((card_types.get("characteristics") or {}).items())
        }))
        self._validate_unique_names(model)

        self._abstract_text_groups(model)

        # ``doc`` is derived from ``rule``: documenting happens first, then
        # the attributes the user does not want in the output are removed.
        if self._documenter is not None:
            self._documenter.apply(model)

        if self._strip:
            strip_attributes(model, self._strip)
        return model

    # -- selection ---------------------------------------------------------

    def _partition(
        self, points: Sequence[VariationPoint]
    ) -> tuple[list[VariationPoint], list[str]]:
        selected: list[VariationPoint] = []
        excluded: list[str] = []

        for point in points:
            category = point.get("category", "functional")
            if not self._has_information(point):
                # Never observed in this expansion (all values missing): its
                # template placeholder is pruned later.
                continue
            if category in self._included:
                selected.append(point)
            else:
                excluded.append(str(point.get("name")))

        return selected, excluded

    @staticmethod
    def _has_information(point: VariationPoint) -> bool:
        return bool(
            point.get("variants")
            or point.get("child_points")
            or point.get("statistics")
        )

    def _combine_power_toughness(
        self, points: list[VariationPoint]
    ) -> list[VariationPoint]:
        """Replace separate power/toughness points by one combined point."""
        power = next((p for p in points if p.get("name") == "power"), None)
        toughness = next(
            (p for p in points if p.get("name") == "toughness"), None
        )

        if power is None or toughness is None:
            return points

        # An expansion without any printed power/toughness has nothing to
        # model: the template placeholder is pruned.
        if not power.get("statistics") or not toughness.get("statistics"):
            return [p for p in points if p not in (power, toughness)]

        combined = {
            "name": naming.POWER_TOUGHNESS,
            "source_attributes": ["power", "toughness"],
            "category": "functional",
            "total_observations": power.get("total_observations", 0),
            "missing_observations": max(
                power.get("missing_observations", 0),
                toughness.get("missing_observations", 0),
            ),
            "child_points": [power, toughness],
        }
        rest = [p for p in points if p not in (power, toughness)]
        return [*rest, combined]

    # -- integration -------------------------------------------------------

    def _integrate(
        self, model: FeatureModel, point: VariationPoint
    ) -> FeatureModel:
        source = str(point["name"])
        self._current_names = list(model.get_features())
        prepared = self._prepare(point)
        if source == naming.POWER_TOUGHNESS:
            variation_model = self._power_toughness.build(
                {
                    naming.top_level_name(child["name"]): {
                        **child,
                        "name": naming.top_level_name(child["name"]),
                    }
                    for child in prepared["child_points"]
                }
            )
        else:
            variation_model = self._select_builder(prepared).build(prepared)

        return self._integrator.integrate(
            model,
            variation_model,
            variation_model.root.name,
            int(point.get("missing_observations", 0) or 0),
        )

    def _prepare(self, point: VariationPoint) -> dict[str, Any]:
        """Rename a point and its children to UVL feature names."""
        prepared = deepcopy(dict(point))
        source = str(point["name"])

        if source == naming.POWER_TOUGHNESS:
            return prepared

        prepared["name"] = naming.top_level_name(source)

        if source in COLOR_POINTS:
            merged: dict[str, dict[str, Any]] = {}
            for variant in prepared.get("variants", []):
                name = naming.color_variant_name(source, variant["name"])
                if name in merged:
                    merged[name]["occurrences"] += variant.get("occurrences", 0)
                else:
                    merged[name] = {**variant, "name": name}
            prepared["variants"] = list(merged.values())

        if source == "text_rules":
            taken = {f.name for f in self._current_names}
            return self._prepare_text(prepared, taken)

        if source == "mana_cost":
            # Per-symbol breakdowns (e.g. "variable_symbol:X") duplicate the
            # aggregate component and only inflate the model: drop them.
            prepared["child_points"] = [
                child
                for child in prepared.get("child_points", [])
                if ":" not in child["name"]
            ]
            for child in prepared["child_points"]:
                child["name"] = naming.mana_component_name(child["name"])
                # Components always exist once the cost exists; absence of
                # the whole cost is expressed by the optional "Mana Cost".
                child["missing_observations"] = 0

        return prepared

    def _prepare_text(
        self, point: dict[str, Any], taken: set[str]
    ) -> dict[str, Any]:
        """Rename the text-rules subtree to unique, readable feature names."""
        point["name"] = naming.text_point_name(point["name"])
        group = str(point.get("group", ""))

        for child in point.get("child_points", []):
            child["group"] = child["name"]
            self._prepare_text(child, taken)

        for variant in point.get("variants", []):
            name = uvl_text.feature_name(
                naming.text_variant_name(group, variant["name"])
            )
            if name in taken:
                name = naming.text_collision_name(name)
            taken.add(name)
            variant["name"] = name
            for child in variant.get("child_points", []):
                child["name"] = naming.ability_value_name(name, child["name"])

        return point

    def _select_builder(self, point: VariationPoint) -> Any:
        for builder in self._builders:
            if builder.supports(point):
                return builder

        raise ValueError(
            f"No builder supports variation point {point.get('name')!r}."
        )

    def _prune(self, model: FeatureModel, feature_name: str) -> None:
        if model.get_feature_by_name(feature_name) is not None:
            self._integrator.prune(model, feature_name)

    def _prune_unobserved(self, model: FeatureModel, observed: set[str]) -> None:
        """Remove the template characteristics that no card of the expansion has.

        A leftover placeholder (Loyalty before planeswalkers existed) would admit
        cards with a characteristic foreign to the expansion and double the space.
        Names in ``exclude_features`` are left to :meth:`_apply_exclusions`.
        """
        for feature in list(model.root.get_children()):
            if feature.name not in observed and feature.name not in self._exclude:
                self._integrator.prune(model, feature.name)

    def _apply_exclusions(self, model: FeatureModel) -> None:
        """Remove the features the user excluded, and constraints left dangling."""
        for name in self._exclude:
            if model.get_feature_by_name(name) is not None:
                self.unmatched_exclusions.discard(name)
                if model.get_feature_by_name(name).parent is not None:
                    self._integrator.prune(model, name)

        if self._exclude:
            present = {f.name for f in model.get_features()}
            model.ctcs = [c for c in model.ctcs if feature_names(c.ast.root) <= present]

    # Features without game function even though they sit inside a gameplay point:
    # ability words and flavor words "have no special rules meaning" (CR 207.2c/d).
    NON_GAMEPLAY_INSIDE = ("Ability Words",)

    def _flag_non_gameplay(self, model: FeatureModel) -> None:
        for name in self.NON_GAMEPLAY_INSIDE:
            feature = model.get_feature_by_name(name)
            if feature is not None and not any(a.name == "gameplay" for a in feature.get_attributes()):
                feature.add_attribute(Attribute("gameplay", default_value=False))

    def _prune_non_gameplay(self, model: FeatureModel) -> None:
        """Drop every feature flagged ``gameplay false`` (placeholders and inner ones)."""
        for feature in list(model.get_features()):
            if feature is model.root or model.get_feature_by_name(feature.name) is None:
                continue                      # root, or already removed with its parent
            flag = next((a for a in feature.get_attributes() if a.name == "gameplay"), None)
            if flag is not None and flag.default_value is False and feature.parent is not None:
                self._integrator.prune(model, feature.name)
        present = {f.name for f in model.get_features()}
        model.ctcs = [c for c in model.ctcs if feature_names(c.ast.root) <= present]

    @staticmethod
    def _abstract_text_groups(model: FeatureModel) -> None:
        """Pattern groups are structure, not selectable behaviour.

        An ability with a number (``Spell Scry`` > ``Spell Scry Value``) stays concrete.
        """
        root = model.get_feature_by_name("Text Rules")
        if root is None:
            return
        stack = [root]
        while stack:
            feature = stack.pop()
            children = [c.name for c in feature.get_children()]
            if children and not naming.has_only_values(feature.name, children):
                feature.is_abstract = True
            stack.extend(feature.get_children())

    @staticmethod
    def _card_type_statistics(type_point: VariationPoint | None) -> Mapping[str, Any]:
        for child in (type_point or {}).get("child_points", []):
            if child.get("name") == "card_types":
                return child.get("statistics") or {}
        return {}

    def _derive_constraints(self, model: FeatureModel) -> list[Any]:
        return [c for rule in self._rules for c in rule.derive(model)]

    @staticmethod
    def _validate_unique_names(model: FeatureModel) -> None:
        seen: set[str] = set()
        for feature in model.get_features():
            if feature.name in seen:
                raise ValueError(f"Duplicate feature name {feature.name!r}.")
            seen.add(feature.name)
