"""How many expansions and cards does the downloaded dataset contain?

    python scripts/dataset_stats.py                  # totals + breakdowns
    python scripts/dataset_stats.py --csv stats.csv  # also one row per expansion

Needs Phase 1 (Scryfall) data. "Cards" can mean three different things, so
all three are reported:

* printings   - every row of the CSVs (a card reprinted in 10 sets counts 10 times);
* oracle cards - distinct ``oracle_id`` (the card as a game object, regardless of reprints);
* names       - distinct card names (what a player would call "a card").
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
csv.field_size_limit(10**9)

from mtg_variability.config import PipelineConfig  # noqa: E402
from mtg_variability.utils.expansion_files import split_stem  # noqa: E402


def read_rows(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--csv", type=Path, help="Write one row per expansion here.")
    args = parser.parse_args(argv)
    config = PipelineConfig.from_toml(args.config)

    catalog = {r["code"]: r for r in read_rows(config.expansions_file)} if config.expansions_file.is_file() else {}
    per_expansion, oracle_ids, names = [], set(), set()
    prints_by_type, sets_by_type = Counter(), Counter()
    prints_by_year, sets_by_year = Counter(), Counter()
    first_print: dict[str, str] = {}
    has_oracle = True

    for path in sorted(config.products_dir.glob("*.csv")):
        _, rest = path.stem.split("-", 1)
        code = rest.split("-", 1)[0]
        rows = list(read_rows(path))
        if rows and "oracle_id" not in rows[0]:
            has_oracle = False
        info = catalog.get(code, {})
        date = info.get("release_date", "")
        year = date[:4] or "unknown"
        kind = info.get("type") or "unknown"
        local = {r.get("oracle_id") or r.get("name") for r in rows}
        for row in rows:
            oracle_ids.add(row.get("oracle_id") or row.get("name"))
            names.add(row.get("name"))
            first_print.setdefault(row.get("oracle_id") or row.get("name"), date)
        per_expansion.append({"code": code, "name": info.get("name", ""), "release_date": date, "set_type": kind,
                              "printings": len(rows), "oracle_cards": len(local),
                              "scryfall_card_count": info.get("card_count", "")})
        sets_by_type[kind] += 1; prints_by_type[kind] += len(rows)
        sets_by_year[year] += 1; prints_by_year[year] += len(rows)

    if not per_expansion:
        print(f"No CSV files found in {config.products_dir}. Run phase1_download.py first.")
        return 1
    new_by_year = Counter((d or "unknown")[:4] or "unknown" for d in first_print.values())

    print(f"Expansions (sets) : {len(per_expansion)}")
    print(f"Printings (rows)  : {sum(e['printings'] for e in per_expansion):,}")
    print(f"Oracle cards      : {len(oracle_ids):,}" + ("" if has_oracle else "   (!) no oracle_id column: counted by name"))
    print(f"Distinct names    : {len(names):,}")
    print("\nBy set type (sets / printings):")
    for kind, n in sets_by_type.most_common():
        print(f"  {kind:<18}{n:>6}{prints_by_type[kind]:>10,}")
    print("\nBy year (sets / printings / new oracle cards):")
    for year in sorted(sets_by_year):
        print(f"  {year:<8}{sets_by_year[year]:>6}{prints_by_year[year]:>10,}{new_by_year.get(year, 0):>8,}")
    if args.csv:
        with args.csv.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(per_expansion[0]))
            writer.writeheader(); writer.writerows(per_expansion)
        print(f"\nPer-expansion table written to {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
