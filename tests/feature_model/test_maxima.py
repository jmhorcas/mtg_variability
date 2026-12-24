"""The cards that reach the maximum of each cardinality."""

import json
from dataclasses import asdict

from fm_helpers import spec

from mtg_variability.analysis.maxima import CardinalityMaxima
from mtg_variability.feature_model.builder import FeatureModelBuilder
from mtg_variability.feature_model.validation import CardConfigurationEncoder
from mtg_variability.variability.extractors import TextRulesExtractor
from mtg_variability.variability.persistence.specification_writer import compact
from mtg_variability.variability.text_rules import TextRuleClassifier

CARDS = [
    {"name": name, "type": "Creature", "text": text} for name, text in (
        ("One", "{T}: Draw a card."),
        ("Twice", "{T}: Draw a card.\n{2}: Draw a card.\n{3}: Draw a card."),     # three abilities, one variant
        ("Two", "Flying\n{T}: Draw a card, then discard a card."),
        ("Also two", "{T}: Destroy target creature. You gain 2 life."),
    )
]


def test_maxima_are_variants_of_one_card_and_match_the_model(template):
    classifier = TextRuleClassifier(["Flying", "Haste"])
    point = TextRulesExtractor(classifier).extract(CARDS)[0]
    model = FeatureModelBuilder(template).build(spec(json.loads(json.dumps(compact(asdict(point))))))
    encoder, maxima = CardConfigurationEncoder(model, classifier), CardinalityMaxima(model)
    for card in CARDS + [CARDS[2]]:                       # a reprint does not count twice
        maxima.add(card["name"], "TST", encoder.selection(card))

    rows = {r["variation_point"].split(" > ")[-1]: r for r in maxima.rows()}
    assert all(r["cards_maximum"] == r["model_maximum"] for r in rows.values())

    effect = rows["Activated Effect"]
    assert (effect["cards_maximum"], effect["cards_at_maximum"]) == (2, 2)
    assert effect["example_cards"] == "Two (TST); Also two (TST)"
    assert effect["variants_of_first_example"] == "Activated Discard; Activated Draw"
    assert rows["Activated Abilities Count"]["example_cards"] == "Twice (TST)"
    assert rows["Text Rules (abilities of the whole card)"]["cards_maximum"] == 3
    assert rows["Text Rules (patterns of the whole card)"]["example_cards"] == "Two (TST)"
