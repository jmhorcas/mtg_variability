"""The exact counter against the enumeration of the Z3 plugin."""

import random

import pytest
from flamapy.metamodels.fm_metamodel.transformations import UVLReader
from flamapy.metamodels.z3_metamodel.operations import Z3ConfigurationsNumber
from flamapy.metamodels.z3_metamodel.transformations import FmToZ3

from mtg_variability.analysis.counting import ConfigurationCounter
from mtg_variability.analysis.exact_counting import ExactCounter, UnsupportedConstraint
from mtg_variability.feature_model.z3_translation import to_z3

# The kinds of constraints of a card: guards, sums, colours and a value split in two.
CARD = """features
    Card
        mandatory
            Types
                or
                    Creature
                    Land
            "Mana Value" {abstract}
                alternative
                    Integer "Mana Value Standard"
                    Integer "Mana Value Outlier"
            Layout
                alternative
                    normal
                    split
        optional
            Colors
                or
                    "Color White"
                    "Color Blue"
            "Color Identity"
                or
                    "Color Identity White"
                    "Color Identity Blue"
            "Mana Cost" {abstract}
                mandatory
                    Integer "White Mana"
                    Integer "Generic Mana"
            PowerToughness
constraints
    "White Mana" => (("White Mana" >= 0) & ("White Mana" <= 1))
    "Generic Mana" => (("Generic Mana" >= 0) & ("Generic Mana" <= 2))
    "Mana Value Standard" => (("Mana Value Standard" >= 0) & ("Mana Value Standard" <= 2))
    "Mana Value Outlier" => (("Mana Value Outlier" == 5) | ("Mana Value Outlier" == 9))
    "Mana Cost" => (("Mana Value Standard" + "Mana Value Outlier") >= ("White Mana" + "Generic Mana"))
    ("Mana Cost" & normal) => (("Mana Value Standard" + "Mana Value Outlier") == ("White Mana" + "Generic Mana"))
    (!"Mana Cost" & normal) => (("Mana Value Standard" + "Mana Value Outlier") == 0)
    Creature => PowerToughness
    PowerToughness => Creature
    Land => !"Mana Cost"
    "Color White" => "Color Identity White"
    ("White Mana" > 0) => "Color Identity White"
    "Color Blue" => "Color Identity Blue"
"""

TEXT = """features
    Card
        optional
            "Text Rules" {abstract}
                optional
                    "Keyword Abilities" {abstract}
                        [1..3]
                            Flying {pattern 1}
                            Haste {pattern 1}
                            Scry {pattern 1}
                                optional
                                    Integer "Scry Value"
                    "Triggered Abilities" {abstract}
                        mandatory
                            Integer "Triggered Abilities Count"
                        optional
                            "Triggered Effect" {abstract}
                                [1..2]
                                    "Triggered Draw" {pattern 1}
                                    "Triggered Destroy" {pattern 1}
constraints
    "Scry Value" => (("Scry Value" >= 1) & ("Scry Value" <= 3))
    "Triggered Abilities Count" => (("Triggered Abilities Count" >= 1) & ("Triggered Abilities Count" <= 3))
    ("Triggered Abilities Count" + sum(pattern, "Keyword Abilities")) <= 3
    sum(pattern, "Text Rules") <= 3
"""


def read(tmp_path, text):
    path = tmp_path / "m.uvl"
    path.write_text(text)
    return UVLReader(str(path)).transform()


def z3(model):
    return Z3ConfigurationsNumber().execute(FmToZ3(model).transform()).get_result()


@pytest.mark.parametrize("text", [CARD, TEXT])
def test_every_kind_of_constraint_is_counted_as_z3_does(tmp_path, text):
    model = read(tmp_path, text)
    exact = ExactCounter(model).count()
    assert exact == z3(model)
    assert exact < ConfigurationCounter(model).count()


def _random_model(rng):
    """A tree of Boolean features and small numbers with random constraints."""
    booleans, numbers, lines = [], [], ["features", "    Root {w 1}"]

    def grow(depth, tabs):
        for _ in range(rng.randint(1, 2)):
            size = rng.randint(1, 3)
            low = rng.randint(0, size)
            lines.append("    " * tabs + f"[{low}..{rng.randint(max(1, low), size)}]")
            for _ in range(size):
                if rng.random() < 0.3 and len(numbers) < 3:
                    numbers.append(f"N{len(numbers)}")
                    lines.append("    " * (tabs + 1) + f"Integer {numbers[-1]}")
                    continue
                booleans.append(f"B{len(booleans)}")
                lines.append("    " * (tabs + 1) + booleans[-1] + (" {w 1}" if rng.random() < 0.7 else " {w 2}"))
                if depth and rng.random() < 0.5 and len(booleans) < 7:
                    grow(depth - 1, tabs + 2)

    grow(2, 2)
    rules = [f"{n} => (({n} >= 0) & ({n} <= 2))" for n in numbers]
    any_feature = booleans + numbers

    def linear():
        terms = rng.sample(numbers, rng.randint(1, len(numbers))) if numbers else []
        if not terms or rng.random() < 0.4:
            terms.append(f"sum(w, {rng.choice(['Root', *booleans])})")
        return " + ".join(terms)

    for _ in range(rng.randint(1, 4)):
        a, b = rng.choice(any_feature), rng.choice(any_feature)
        rules.append(rng.choice([
            f"{a} => !{b}", f"{a} => {b}", f"({a} & {b}) => ({linear()} == {rng.randint(0, 2)})",
            f"({linear()}) <= {rng.randint(0, 4)}", f"{a} => (({linear()}) >= ({linear()}))",
            f"(({linear()}) > 1) => {b}",
        ]))
    return "\n".join([*lines, "constraints", *("    " + r for r in rules)]) + "\n"


@pytest.mark.parametrize("seed", range(40))
def test_random_models_are_counted_as_z3_does(tmp_path, seed):
    text = _random_model(random.Random(seed))
    model = read(tmp_path, text)
    if ConfigurationCounter(model).count() > 1500:
        pytest.skip("too many configurations to enumerate in a test")
    assert ExactCounter(model).count() == z3(model), text


def with_feature(tmp_path, text, name):
    """Z3 count of the same model with the feature forced by a constraint."""
    return z3(read(tmp_path, f'{text}    "{name}"\n'))


@pytest.mark.parametrize("text", [CARD, TEXT, *(_random_model(random.Random(seed)) for seed in range(100, 125))])
def test_configurations_with_each_feature_are_those_of_z3(tmp_path, text):
    model = read(tmp_path, text)
    if ConfigurationCounter(model).count() > 400:
        pytest.skip("too many configurations to enumerate once per feature")
    counter = ExactCounter(model)
    names = [f.name for f in model.get_features()]
    total = counter.count()
    assert counter.counts_with(names) == {name: with_feature(tmp_path, text, name) for name in names}, text
    assert counter.count() == total


def test_a_subtree_only_applies_its_own_constraints(tmp_path):
    counter = ExactCounter(read(tmp_path, TEXT))
    # 3 keywords, one with an optional value 1..3 (5 states: absent, plain, 1, 2, 3)
    assert counter.subtree_count("Keyword Abilities") == 2 * 2 * 5 - 1
    assert counter.subtree_count("Not there") == 0


def test_unknown_constraints_are_not_ignored(tmp_path):
    text = "features\n    R\n        optional\n            Integer X\nconstraints\n    X => ((X >= 0) & (X <= 3))\n    (X * X) <= 4\n"
    with pytest.raises(UnsupportedConstraint):
        ExactCounter(read(tmp_path, text)).count()


def test_numbers_without_bounds_are_an_error(tmp_path):
    with pytest.raises(UnsupportedConstraint, match="bounds"):
        ExactCounter(read(tmp_path, "features\n    R\n        optional\n            Integer X\n")).count()


@pytest.mark.parametrize("bounds", ["0..2", "1..3", "2..2", "2..4"])
def test_group_translation_means_the_same_as_the_plugin(tmp_path, bounds):
    leaves = "".join(f"                        F{i}\n" for i in range(4))
    model = read(tmp_path, f"features\n    R\n        optional\n            G\n                [{bounds}]\n{leaves}")
    own = Z3ConfigurationsNumber().execute(to_z3(model)).get_result()
    assert own == z3(model) == ExactCounter(model).count()


def _model_with_clauses_across_branches(rng):
    """Four groups of three optional features, and clauses that mix features of several of them."""
    names = [f"F{branch}{i}" for branch in range(4) for i in range(3)]
    lines = ["features", "    Root"]
    for branch in range(4):
        lines += ["        mandatory", f"            P{branch}", "                optional"]
        lines += [f"                    F{branch}{i}" for i in range(3)]
    clauses = [
        [(name, rng.random() < 0.6) for name in rng.sample(names, rng.randint(2, 4))]
        for _ in range(rng.randint(5, 10))
    ]
    lines += ["constraints"] + ["    " + " | ".join(("" if v else "!") + n for n, v in c) for c in clauses]
    return "\n".join(lines) + "\n", names, clauses


@pytest.mark.parametrize("seed", range(150))
def test_clauses_across_branches_are_counted_as_by_enumeration(tmp_path, seed):
    """The branches are joined one by one, and the result must not depend on what is merged meanwhile."""
    text, names, clauses = _model_with_clauses_across_branches(random.Random(seed))
    valid = [
        chosen for chosen in ({n for i, n in enumerate(names) if bits >> i & 1} for bits in range(1 << len(names)))
        if all(any((name in chosen) == value for name, value in clause) for clause in clauses)
    ]
    counter = ExactCounter(read(tmp_path, text))
    assert counter.count() == len(valid)
    assert counter.counts_with(names) == {n: sum(n in chosen for chosen in valid) for n in names}
