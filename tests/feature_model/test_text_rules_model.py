"""Text rules in the feature model."""

from fm_helpers import spec

from mtg_variability.feature_model.builder import FeatureModelBuilder


def _multi(name, variants, low=1, high=2, missing=0, total=10):
    return {
        "name": name, "category": "functional", "total_observations": total,
        "missing_observations": missing,
        "variants": [{"name": v, "occurrences": 1} for v in variants],
        "statistics": {"minimum_cardinality": low, "maximum_cardinality": high},
    }


def _category(name, count_high, groups, missing=3):
    return {
        "name": name, "category": "functional", "total_observations": 10,
        "missing_observations": missing,
        "child_points": [
            {"name": f"{name}_count", "total_observations": 7,
             "statistics": {"numeric_minimum": 1, "numeric_maximum": count_high}},
            *groups,
        ],
    }


def _model(template):
    text = {
        "name": "text_rules", "category": "functional",
        "total_observations": 10, "missing_observations": 1,
        "child_points": [
            _multi("keyword_abilities", ["Flying", "Haste"], missing=4),
            _category("triggered_abilities", 3, [
                _multi("trigger_condition", ["Attacks", "Dies"]),
                _multi("triggered_effect", ["Destroy", "Draw"]),
            ]),
            _category("spell_abilities", 2, [_multi("spell_effect", ["Destroy"], high=1)], missing=6),
        ],
    }
    return FeatureModelBuilder(template).build(spec(text))


def relation_min(feature):
    relation = next(r for r in feature.parent.get_relations() if feature in r.children)
    return relation.card_min


def test_categories_are_optional_when_some_card_lacks_them(template):
    model = _model(template)

    for name in ("Keyword Abilities", "Triggered Abilities", "Spell Abilities"):
        assert relation_min(model.get_feature_by_name(name)) == 0


def test_counts_and_pattern_groups_are_modeled(template):
    model = _model(template)
    triggered = model.get_feature_by_name("Triggered Abilities")

    assert {c.name for c in triggered.get_children()} == {
        "Triggered Abilities Count", "Trigger Condition", "Triggered Effect",
    }
    assert model.get_feature_by_name("Triggered Abilities Count").is_numerical()


def test_effect_names_are_unique_per_category(template):
    model = _model(template)

    assert model.get_feature_by_name("Triggered Destroy") is not None
    assert model.get_feature_by_name("Spell Destroy") is not None


def test_pattern_groups_are_abstract(template):
    model = _model(template)

    assert model.get_feature_by_name("Trigger Condition").is_abstract
    assert model.get_feature_by_name("Text Rules").is_abstract


def test_same_pattern_name_in_two_groups_gets_distinct_features(template):
    """'Enters as a copy' exists as static and as replacement pattern."""
    text = {
        "name": "text_rules", "category": "functional", "total_observations": 10,
        "missing_observations": 0,
        "child_points": [
            _category("static_abilities", 2, [_multi("static_pattern", ["Enters as a copy", "Conditional"])]),
            _category("replacement_effects", 2, [_multi("replacement_pattern", ["Enters as a copy", "Instead"])]),
        ],
    }
    model = FeatureModelBuilder(template).build(spec(text))

    static = model.get_feature_by_name("Static Enters as a copy")
    replacement = model.get_feature_by_name("Replacement Enters as a copy")

    assert static.parent.name == "Static Pattern"
    assert replacement.parent.name == "Replacement Pattern"
    assert not any("(Ability)" in f.name for f in model.get_features())
