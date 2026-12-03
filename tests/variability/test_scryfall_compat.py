"""Phase 2 / validation behave on Scryfall-shaped rows (multi-face cards)."""

from flamapy.metamodels.fm_metamodel.transformations import UVLReader

from mtg_variability.feature_model.validation import CardConfigurationEncoder
from mtg_variability.variability.text_rules import TextRuleClassifier


def classify(text, name, type_line="Creature"):
    return TextRuleClassifier(["Flying"], ["Destroy"]).classify(text, name, type_line)


def test_every_face_name_is_replaced_in_multi_face_text():
    text = "Whenever Jace, Vryn's Prodigy attacks, draw a card.\nWhen Jace, Telepath Unbound enters the battlefield, scry 1."
    profile = classify(text, "Jace, Vryn's Prodigy // Jace, Telepath Unbound")

    conditions = profile.categories["triggered_abilities"].groups["trigger_condition"]
    assert conditions == {"Attacks", "Enters the battlefield"}      # no ", Vryn's..." left behind


def test_multi_word_subtypes_are_read_from_the_type_line(tmp_path):
    path = tmp_path / "m.uvl"
    path.write_text("""features
\t"MTG Card"
\t\tmandatory
\t\t\t"Type Line" {abstract}
\t\t\t\tmandatory
\t\t\t\t\t"Card Types" {abstract}
\t\t\t\t\t\tor
\t\t\t\t\t\t\tCreature
\t\t\t\t\t\t\t\tmandatory
\t\t\t\t\t\t\t\t\t"Creature subtypes" {abstract}
\t\t\t\t\t\t\t\t\t\tor
\t\t\t\t\t\t\t\t\t\t\t"Time Lord"
\t\t\t\t\t\t\t\t\t\t\tHuman
""")
    encoder = CardConfigurationEncoder(UVLReader(str(path)).transform())

    chosen = encoder.selection({"type": "Legendary Creature \u2014 Time Lord Human"})

    assert {"Creature", "Time Lord", "Human"} <= set(chosen)
