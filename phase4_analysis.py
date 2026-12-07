"""Phase 4: complexity / evolution analysis (datasets for plots and papers).

    python phase4_analysis.py                  # all expansions
    python phase4_analysis.py --card-level     # + one row per card
    python phase4_analysis.py --limit 20       # quick try
"""

from __future__ import annotations

import argparse
from pathlib import Path

from mtg_variability.analysis.phase4 import Phase4Options, run_phase4


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--card-level", action="store_true", help="Also write cards.csv.")
    parser.add_argument("--limit", type=int, help="Only the first N expansions.")
    parser.add_argument("--cumulative-step", type=int, default=1,
                        help="Build the cumulative model every N expansions "
                             "(default 1 = exact but slow, ~20 min; 0 = skip).")
    parser.add_argument("--z3-limit", type=int, default=2000,
                        help="Count variation points with the Z3 plugin up to this size "
                             "(it enumerates ~200 configurations/s; 0 disables).")
    parser.add_argument("--set-types", nargs="+", metavar="TYPE",
                        help="Only sets of these Scryfall types (default: [scope] set_types).")
    args = parser.parse_args(argv)
    run_phase4(args.config, Phase4Options(
        card_level=args.card_level, limit=args.limit, cumulative_step=args.cumulative_step, z3_limit=args.z3_limit,
        set_types=tuple(args.set_types) if args.set_types else None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
