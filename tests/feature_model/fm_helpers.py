"""Spec-building helpers for Phase 3 tests."""


def numeric(name, low, high, missing=0, total=10, **extra):
    return {
        "name": name,
        "category": "functional",
        "total_observations": total,
        "missing_observations": missing,
        "variants": [],
        "statistics": {"numeric_minimum": low, "numeric_maximum": high},
        **extra,
    }


def categorical(name, variants, missing=0, category="functional"):
    return {
        "name": name,
        "category": category,
        "total_observations": 10,
        "missing_observations": missing,
        "variants": [{"name": v, "occurrences": 1} for v in variants],
    }


def spec(*points):
    return {
        "schema_version": 1,
        "expansion_code": "TST",
        "expansion_name": "Test",
        "total_cards": 10,
        "variation_points": list(points),
    }
