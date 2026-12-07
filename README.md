# MTG Variability: Software Product Line analysis of Magic: The Gathering

Formal variability analysis of MTG cards with Software Product Line
engineering. Cards are *products*; the output is a dataset of **UVL feature
models** (one per expansion plus a global one) ready for Flamapy / Z3.

> Why every design choice was made: [`doc/DESIGN_DECISIONS.md`](doc/DESIGN_DECISIONS.md).

## Phases

| Phase | Entry point | Input | Output |
|-------|-------------|-------|--------|
| 1. Data | `phase1_download.py` | **Scryfall** (bulk data or API) | `data/cards/<NNNN>-<CODE>-<name>.csv` (one per expansion) |
| 2. Variability | `phase2_variability.py` | CSVs + Comprehensive Rules | `data/variability/<CODE>.json` |
| 3. Feature models | `phase3_featuremodel.py` | JSON + expert template | `uvl_models/generated/<NNNN>-<CODE>.uvl`, `ALL_EXPANSIONS.uvl` |
| 4. Analysis | `phase4_analysis.py` | UVL models + CSVs | `data/analysis/*.csv`, `summary.json` |
| (figures) | `phase4_plots.py` | analysis CSVs | `data/analysis/figures/*.svg/.pdf` |
| (web app) | `build_site.py` | everything above | `site/` (static, open `index.html`) |

Files keep the Phase 1 order as a prefix (`0001-LEA.json`, `0001-LEA.uvl`), so
sorting by name sorts by expansion order. Unprefixed files are still read.

```bash
pip install -r requirements.txt          # flamapy 2.9.0.dev0 + Z3 plugin
python phase1_download.py --limit-sets 3 # first trial: 3 sets (set [scryfall] contact in config.toml!)
python phase1_download.py                # all sets, Scryfall bulk data (recommended)
python phase1_download.py --source api   # /cards/search set by set (slower, 2 requests/s)
python phase1_download.py --clean        # move data from the old mtgsdk download aside first
python main.py --phases 2 3 --set-types expansion   # only sets of type "expansion" (also core, masters...)
python scripts/dataset_stats.py          # how many expansions / printings / oracle cards were downloaded
python main.py                           # phases 2 and 3 (offline, ~1 min)
python main.py --phases 3 --validate     # + Z3 coverage check
python phase3_featuremodel.py --expansion LEA --validate
python phase3_featuremodel.py --include-categories functional collection
python phase3_featuremodel.py --no-outliers          # or --outlier-k 2.5
python phase3_featuremodel.py --no-doc               # no 'doc' attribute
python phase3_featuremodel.py --no-rule              # no 'rule' (and no 'doc')
python phase3_featuremodel.py --no-compact           # one block per relation
python phase3_featuremodel.py --verify-read          # re-read every file with UVLReader
python phase3_featuremodel.py --validate-only --validate-sample 10 [--index-range 1 300]
python phase3_featuremodel.py --validate-only --global-only --global-cards 1
python phase4_analysis.py [--card-level] [--cumulative-step 10] [--z3-limit 2000]
python phase4_plots.py [--x year|order] [--yscale log|linear] [--formats svg pdf png]
python build_site.py && python -m http.server -d site   # or open site/index.html
python -m pytest
```

`config.toml` holds the paths (cards, JSON, templates, taxonomy and the
Comprehensive Rules text file).

## Phase 1: Scryfall

`mtgsdk` is no longer maintained; Phase 1 now reads [Scryfall](https://scryfall.com/docs/api).

* **Bulk data (default)**: Scryfall asks to use its daily bulk files for large
  downloads. `default_cards` (~0.5 GB, every print) is downloaded once, streamed
  and split into one small file per set (`data/scryfall/`). Scryfall now offers
  it as JSON Lines (`jsonl_download_uri`); the older JSON array (`download_uri`)
  and gzip are also understood. Files on
  `*.scryfall.io` have no rate limit.
* **API mode** (`--source api`): one paginated `/cards/search` per set
  (`unique=prints`). Limits are enforced: 2 requests/s on search, 10/s elsewhere,
  a 30 s wait after HTTP 429, and a descriptive `User-Agent` + `Accept` header
  (Scryfall blocks generic ones: set `contact` in `[scryfall]`).
* Sets are ordered by release date (ties by code) and numbered `0001`, `0002`...
  Tokens/memorabilia sets, and tokens/emblems/art-series cards are excluded by
  default; digital-only cards are kept. All of it is configurable in `[scryfall]`.
* One row per card with the **same column names as before** (so Phases 2-4 do
  not change) plus Scryfall columns (`keywords`, `oracle_id`, `type_line_full`,
  `set_type`...). For multi-face cards (split, transform, modal, adventure...)
  `type`, `mana_cost`, power/toughness and colors come from the card or, if
  absent, from the **front face**; `text` joins the Oracle text of all faces.
* If `data/cards` holds files from another source, Phase 1 refuses to mix them
  (use `--clean`, which moves the old data and its derived outputs to
  `data/backup_previous_source/`). Phases 2 and 3 remove stale files when they
  rebuild everything.

> The Scryfall code was tested with simulated responses (no network access
> was available while writing it). Run `python phase1_download.py --limit-sets 3`
> first.

## Analysing only some kinds of sets

Phase 1 downloads every set; Phases 2-4 can be restricted by Scryfall `set_type`
(`core`, `expansion`, `masters`, `commander`, `promo`, `alchemy`, `box`, `funny`...)
without downloading again:

```bash
python phase2_variability.py --all --set-types expansion
python phase3_featuremodel.py --set-types expansion      # the global model uses only those
python phase4_analysis.py --set-types expansion
python main.py --phases 2 3 --set-types core expansion   # or set it permanently in [scope] of config.toml
```

The filtered run **removes** the JSON/UVL files of the other types from the
output folders (they can be regenerated). To keep both datasets, use a second
`config.toml` with other `variability_dir`, `uvl_output_dir` and `analysis_dir`.

## Output format and reports

* UVL files are written with **compact relations** (`UVLWriter.set_compact_relations(True)`)
  and are **pure ASCII** (see design notes: typographic quotes, dashes and `∞`
  are transliterated; `"` and `.` never appear in feature names, `'` never in
  attribute strings), so they read the same with any locale/encoding.
* Timings measured with `utils.Timer` are stored in `data/reports/phase3_timings.csv`
  and `phase4_timings.csv` (`phase,scope,step,seconds,details`; steps: load,
  build, write, verify_read, validate, count_space, observe_cards...).

## Phase 4 outputs (`data/analysis/`)

Column names are self-explanatory and **every column is described** in
`data_dictionary.csv` (also in the web app, *Glossary* tab, and as tooltips).
Configuration-space sizes are **exact integers** (`model_space`) plus their
`a x 10^b` form (`model_space_sci`) and `log10`.

| File | Content |
|------|---------|
| `expansions.csv` | per expansion: cards, distinct configurations observed, novelty, cards sharing a configuration (%), card complexity, model size, model space, **% of the model space observed**, % of model features used, **% of validated cards accepted by the model**, and the cumulative model of expansions 1..k |
| `variation_points.csv` | per variation point of the global model: structural space, **space counted with the Z3 plugin** (small points), observed distinct configurations, % observed, cards using it |
| `variation_point_evolution.csv` | the same observed counts expansion by expansion (cumulative) |
| `top_level_space.csv` | space of each top-level point per expansion |
| `feature_first_seen.csv` | first expansion (and year) using each feature |
| `cards.csv` | (`--card-level`) one row per card |
| `summary.json`, `chart_descriptions.json` | global figures; title and explanation of every chart |

The model space is the exact number of configurations allowed by the tree and
by the numeric domains (**upper bound**: cross-tree constraints are not applied).
The flamapy Z3 plugin enumerates configurations (~200 per second), so it counts
small variation points *with* their constraints and cross-checks the counter
(`z3_matches_structural`); the full model (10^400) is counted structurally.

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

> The figures below, the models in `uvl_models/generated/`, `data/analysis/` and `site/` were produced from the **previous mtgsdk dataset**. Re-run the pipeline after downloading from Scryfall (`python phase1_download.py --clean && python main.py --phases 2 3 --validate`, then Phases 4/plots/site) to replace them.

Every generated model is checked with the flamapy Z3 plugin
(`Z3Satisfiable`, `Z3SatisfiableConfiguration`); each card is encoded as a
closed-world configuration. Results are stored in
`data/reports/phase3_validation.csv` (and feed Phase 4). Last run:
773/773 models satisfiable; 5,419/5,420 sampled cards (10 per expansion)
accepted by their own model; 605/610 by the global one. The only rejected
cards have no recognizable card type (56 of 79,446 in the dataset: sticker
sheets, Theros Hero cards, two Un-card oddities; see `doc/DESIGN_DECISIONS.md`).

## Flamapy 3.0

Large `[a..b]` groups are relaxed to `or` today because flamapy-z3 2.9 is
exponential on them. See the migration notes in
`mtg_variability/feature_model/variation_points/cardinality.py`
(`RELAX_LARGE_GROUPS`).
