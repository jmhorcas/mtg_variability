"""Written UVL: compact relations, pure ASCII, optional doc/rule."""

import sys
from pathlib import Path

import pytest
from fm_helpers import categorical, numeric, spec

sys.path.insert(0, str(Path(__file__).parents[2]))

from phase3_featuremodel import Phase3Options, read_problems, write_feature_model  # noqa: E402

from mtg_variability.feature_model.builder import FeatureModelBuilder  # noqa: E402
from mtg_variability.feature_model.documentation import RuleDocumenter  # noqa: E402
from mtg_variability.rules import ComprehensiveRules  # noqa: E402

CR = "Contents\n100. General\n202. Mana\n202.3. The mana value of an object’s cost is ∞ big.\nGlossary\n100. General\n202. Mana\n202.3. The mana value of an object’s cost is ∞ big.\nGlossary\n"


@pytest.fixture
def rules(tmp_path):
    p = tmp_path / "cr.txt"; p.write_text(CR, encoding="utf-8")
    return ComprehensiveRules.from_file(p)


def build(template, rules, strip=()):
    return FeatureModelBuilder(
        template, documenter=RuleDocumenter(rules), strip=strip
    ).build(spec(numeric("mana_value", 0, 7), categorical("layout", ["normal"])))


def test_output_is_pure_ascii_and_readable(template, rules, tmp_path):
    path = tmp_path / "m.uvl"
    write_feature_model(build(template, rules), path)

    assert path.read_bytes().isascii()
    assert read_problems(path) == ""
    assert "objects cost is infinity big" in path.read_text()


def test_compact_relations_shorten_the_file(template, rules, tmp_path):
    compact, loose = tmp_path / "c.uvl", tmp_path / "l.uvl"
    model = build(template, rules)
    write_feature_model(model, compact, compact=True)
    write_feature_model(model, loose, compact=False)

    assert compact.read_text().count("mandatory") < loose.read_text().count("mandatory")


@pytest.mark.parametrize(
    ("options", "has_doc", "has_rule"),
    [(Phase3Options(), True, True),
     (Phase3Options(include_doc=False), False, True),
     (Phase3Options(include_rule=False), False, False)],
)
def test_doc_and_rule_are_optional(template, rules, tmp_path, options, has_doc, has_rule):
    path = tmp_path / "m.uvl"
    write_feature_model(build(template, rules, options.stripped_attributes), path)
    text = path.read_text()

    assert ("doc '" in text) is has_doc
    assert ("rule '" in text) is has_rule
    assert "gameplay" in text                     # never stripped
