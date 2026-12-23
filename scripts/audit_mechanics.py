"""Which mechanics / types does the pipeline not recognise? (see analysis/audit.py)

    python scripts/audit_mechanics.py            # all downloaded sets
    python scripts/audit_mechanics.py --limit 50
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mtg_variability.analysis.audit import run_audit  # noqa: E402
from mtg_variability.config import PipelineConfig  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--limit", type=int, help="Only the first N expansions.")
    args = parser.parse_args(argv)

    config = PipelineConfig.from_toml(args.config)
    result, files = run_audit(config, args.limit, log=print)

    print(f"Cards audited: {result.cards:,}   (rules/taxonomy version: {result.rules_date or 'unknown'})")
    if result.keywords_column:
        print(f"\nScryfall keywords unknown to the classifier: {len(result.keywords)}")
        for word, s in sorted(result.keywords.items(), key=lambda kv: -kv[1].count)[:15]:
            print(f"  {word:<28}{s.count:>6} cards  first: {s.first_code} {s.first_date}")
    else:
        print("\n(no 'keywords' column: download with the Scryfall Phase 1 to audit keywords)")
    print(f"\nType-line words unknown to the taxonomy: {len(result.type_words)}")
    for (kind, word), s in sorted(result.type_words.items(), key=lambda kv: -kv[1].count)[:15]:
        print(f"  {kind:<22}{word:<24}{s.count:>5} cards  first: {s.first_code} {s.first_date}")
    print("\nAbility lines falling in 'Other ...' buckets, by year (a rising % = uncaptured new wording):")
    for year, s in sorted(result.by_year.items()):
        if s.ability_lines:
            print(f"  {year}  {100 * s.other_lines / s.ability_lines:5.1f} %   ({s.other_lines}/{s.ability_lines})")
    print("\nReports:", *[str(p) for p in files.values()], sep="\n  ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
