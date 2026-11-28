# MTG Variability: Software Product Line analysis of Magic: The Gathering

Formal variability analysis of MTG cards with Software Product Line
engineering. Cards are *products*; the output is a dataset of **UVL feature
models** (one per expansion plus a global one) ready for Flamapy / Z3.

> Why every design choice was made: [`doc/DESIGN_DECISIONS.md`](doc/DESIGN_DECISIONS.md).

## Phases

| Phase | Entry point | Input | Output |
|-------|-------------|-------|--------|
| 1. Data | `phase1_download.py` | MTGSDK API | `data/cards/*.csv` (one per expansion) |
| 2. Variability | `phase2_variability.py` | CSVs + Comprehensive Rules | `data/variability/<CODE>.json` |
| 3. Feature models | `phase3_featuremodel.py` | JSON + expert template | `uvl_models/generated/<CODE>.uvl`, `ALL_EXPANSIONS.uvl` |

```bash
pip install -r requirements.txt          # flamapy 2.9.0.dev0 + Z3 plugin
python main.py                           # phases 2 and 3 (offline, ~1 min)
python main.py --phases 3 --validate     # + Z3 coverage check
python phase3_featuremodel.py --expansion LEA --validate
python phase3_featuremodel.py --include-categories functional collection
python phase3_featuremodel.py --no-outliers          # or --outlier-k 2.5
python -m pytest
```

`config.toml` holds the paths (cards, JSON, templates, taxonomy and the
Comprehensive Rules text file).

## What a model contains

```
MTG Card
  Type Line          supertypes / card types / subtypes (rule 205)
  Mana Value         Integer (+ optional "Half"; outliers apart)
  Layout, Colors, Color Identity
  [Mana Cost]        one Integer per component (Generic, White, ... Hybrid)
  [Color Indicator]
  [PowerToughness]   Integer + optional Half, or alternatives: Star,
                     1 Plus Star, 2 Plus Star, Star Plus 1, 7 Minus Star ...
  [Text Rules]       keyword abilities, ability words and, per category
                     (triggered / activated / static / replacement / spell):
                     a count plus groups of patterns (trigger condition,
                     activation cost, effects...)
  [Rarity, Border, Watermark]   only with --include-categories
```

Features carry `gameplay` (true/false), `rule` (Comprehensive Rules number)
and `doc` (the official excerpt of that rule). Cross-tree constraints derive
from the rules (mana value vs. cost, creature <=> power/toughness, colors in
the color identity...).

## Layout

```
mtg_variability/
  rules/             Comprehensive Rules parser (excerpts, keywords 701/702)
  variability/       phase 2: extractors (Strategy + registry), text_rules/
                     (classifier + pattern catalogs), persistence
  feature_model/     phase 3: builder, variation_points/, constraints/,
                     integration/, documentation, outliers, merging,
                     naming, validation
uvl_models/templates/mtg_card.uvl   expert template (legacy drafts: legacy/)
scripts/benchmark_cardinality_groups.py   Z3 cost of [a..b] groups
doc/DESIGN_DECISIONS.md
```

## Validation status

Every generated model is satisfiable in Z3 and accepts the observed cards
(`--validate` encodes each card as a closed-world configuration). Last full
run: 773/773 models satisfiable; 23,536 of 23,539 sampled cards (up to 60 per
expansion) covered. The three exceptions are listed in the design document.

## Flamapy 3.0

Large `[a..b]` groups are relaxed to `or` today because flamapy-z3 2.9 is
exponential on them. See the migration notes in
`mtg_variability/feature_model/variation_points/cardinality.py`
(`RELAX_LARGE_GROUPS`).
