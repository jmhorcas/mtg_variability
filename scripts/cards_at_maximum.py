"""Which cards reach the maximum of each cardinality [a..b] of a model? (see analysis/maxima.py)

    python scripts/cards_at_maximum.py                             # global model, all its sets
    python scripts/cards_at_maximum.py --set FDN                   # model and cards of one set
    python scripts/cards_at_maximum.py --point "Activated Effect"  # every card, with its variants

Needs Phases 1-3. Phase 4 writes the same table for the global model in
``data/analysis/cardinality_maxima.csv``, and the web app shows it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flamapy.metamodels.fm_metamodel.transformations import UVLReader  # noqa: E402

from mtg_variability.analysis.maxima import CardinalityMaxima  # noqa: E402
from mtg_variability.config import PipelineConfig  # noqa: E402
from mtg_variability.feature_model.validation import CardConfigurationEncoder, read_cards  # noqa: E402
from mtg_variability.rules.source import load_rules  # noqa: E402
from mtg_variability.utils.expansion_files import split_stem  # noqa: E402
from mtg_variability.variability.text_rules import TextRuleClassifier  # noqa: E402

GLOBAL_STEM = "ALL_EXPANSIONS"


def find_maxima(config: PipelineConfig, code: str | None = None) -> CardinalityMaxima:
    """Maxima of the model of a set, or of the global one, among the cards it describes."""
    stems = sorted(p.stem for p in config.uvl_output_dir.glob("*.uvl") if p.stem != GLOBAL_STEM)
    if code:
        stems = [s for s in stems if split_stem(s)[1].upper() == code.upper()]
    if not stems:
        raise SystemExit(f"No model for {code or 'any set'} in {config.uvl_output_dir}: run Phase 3 first.")

    model = UVLReader(str(config.uvl_output_dir / f"{stems[0] if code else GLOBAL_STEM}.uvl")).transform()
    encoder = CardConfigurationEncoder(model, TextRuleClassifier.from_rules(load_rules(config)))
    maxima = CardinalityMaxima(model)
    for stem in stems:
        for path in config.products_dir.glob(f"{stem}-*.csv"):
            for record in read_cards(path):
                maxima.add(record["name"], record.get("set") or split_stem(stem)[1], encoder.selection(record))
    return maxima


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--set", metavar="CODE", help="Model and cards of this set (default: the global model).")
    parser.add_argument("--point", metavar="NAME", help="Only the variation points whose path contains this text; lists all their cards.")
    args = parser.parse_args(argv)

    bounds = find_maxima(PipelineConfig.from_toml(args.config), args.set).bounds
    if args.point:
        bounds = [b for b in bounds if args.point.casefold() in b.path.casefold()]
        if not bounds:
            raise SystemExit(f"No variation point contains '{args.point}'.")

    for bound in bounds:
        row = bound.row()
        print(f"\n{bound.path}: {bound.reached} {bound.unit}, {len(bound.cards)} card(s)")
        if bound.reached != bound.model_maximum:
            print(f"  WARNING: the model allows {bound.model_maximum}. Run Phases 2 and 3 again.")
        if not args.point:
            print(f"  {row['example_cards']}")
            continue
        for name, (code, variants) in bound.cards.items():
            print(f"  {name} ({code})" + (f": {', '.join(variants)}" if variants else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
