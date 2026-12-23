# MTG Variability: Software Product Line analysis of Magic: The Gathering

Formal analysis of the variability of *Magic: The Gathering* cards with Software
Product Line (SPL) engineering. Cards are the *products*; the result is a dataset of
**UVL feature models** (one per expansion plus a global one) that can be analysed
with Flamapy and the Z3 SMT solver, and the data to study how complex the game is
and how it has evolved.

* Design decisions and their rationale: [`doc/DESIGN_DECISIONS.md`](doc/DESIGN_DECISIONS.md)
  (Spanish).
* Index of this file: [Pipeline](#pipeline) · [Install](#installation) ·
  [Quick start](#quick-start) · [Configuration](#configuration-configtoml) ·
  [Scripts and options](#scripts-and-options) · [Outputs](#outputs) ·
  [What a model contains](#what-a-model-contains) · [Recipes](#recipes) ·
  [Troubleshooting](#troubleshooting) · [Project layout](#project-layout)

## Pipeline

```
Scryfall ──► Phase 1 ──► data/cards/NNNN-CODE-Name.csv      one CSV per set, ordered
                              │
        Comprehensive Rules   ▼
        + taxonomy ───────► Phase 2 ──► data/variability/NNNN-CODE.json   variation points
                              │
        expert template       ▼
        mtg_card.uvl ─────► Phase 3 ──► uvl_models/generated/NNNN-CODE.uvl + ALL_EXPANSIONS.uvl
                              │                 (+ Z3 validation report)
                              ▼
                           Phase 4 ──► data/analysis/*.csv  ──► phase4_plots.py ► figures (SVG/PDF)
                 phase4_analyzability.py ──┘ (RQ4)          └─► build_site.py   ► static web app
```

Each phase only reads the files written by the previous one, so any phase can be
re-run alone. The `NNNN` prefix is the chronological order of the expansions.

## Installation

```bash
pip install -r requirements.txt     # flamapy 2.9.0.dev0 (+ Z3 plugin), requests, matplotlib...
python -m pytest                    # ~400 tests, a few seconds
```

Python 3.12+ was used. The pinned Flamapy version matters: older ones write
unquoted names in constraints that cannot be read back.

## Quick start

```bash
# 1. Edit config.toml:  [scryfall] contact = "you@example.org"   (Scryfall asks for it)
python phase1_download.py --limit-sets 3    # trial run: first 3 sets
python phase1_download.py                   # everything (bulk data, ~0.5 GB, a few minutes)
python main.py --phases 2 3 --validate      # variation points, models, Z3 check
python main.py --phases 4                   # analysis datasets (RQ1-RQ3)
python phase4_analyzability.py              # times of the automated analyses (RQ4)
python main.py --config config_all_sets.toml --phases 2 3 4   # complete catalog (RQ5)
python phase4_plots.py                      # figures in data/analysis/figures/
python build_site.py                        # web app in docs/ (open docs/index.html)
```

The figures and the web app answer the research questions of the article. The steps of RQ4
and RQ5 are optional: without them, those two questions are left out of the figures and the
web app says which command is missing.

| Question | Data | Written by |
|----------|------|------------|
| RQ1 Complexity, RQ2 Realization, RQ3 Evolution | `data/analysis/` | `main.py --phases 4` |
| RQ4 Analyzability | `analyzability.csv`, `enumeration.csv` in `data/analysis/` | `phase4_analyzability.py` |
| RQ5 Generality | `data/all_sets/analysis/` | `main.py --config config_all_sets.toml --phases 2 3 4` |

`config_all_sets.toml` is `config.toml` with every set in scope and its own output folders, so
it never touches the results of the main study. If you change another setting, change it in both.

### All sets, or only `core` and `expansion`?

Choose the sets in `config.toml`:

```toml
[scope]
set_types = []                       # every downloaded set
# set_types = ["core", "expansion"]  # only core sets and expansions
```

In both cases, sets that were not published yet on `released_until` are left out.

Then run everything after the download again (Phase 1 is **not** needed: it always
downloads every set):

```bash
python main.py --phases 2 3 --validate      # leave out --validate to skip the Z3 check
python main.py --phases 4
python phase4_analyzability.py              # optional (RQ4)
python phase4_plots.py
python build_site.py
```

The commands are the same in both cases. What happens to the previous results:

| Location | When you run it again |
|----------|-----------------------|
| `data/cards`, `data/expansions`, `data/rules` | Not touched |
| `data/variability`, `uvl_models/generated` | Sets in scope are overwritten; files of the other sets are **deleted**. `ALL_EXPANSIONS.uvl` is built only from the sets in scope |
| `data/analysis` | Overwritten. `analyzability.csv` and `enumeration.csv` only by `phase4_analyzability.py`: run it again too |
| `docs` | Overwritten; trees of models that no longer exist are **deleted** |

Sets keep their Phase 1 number (`0001-LEA`...), so a filtered run has gaps in the numbering.
To keep the previous results, copy those folders first, or use a second config file with
other output folders (`--config`, plus `--output` in `build_site.py`).

For a one-off run, `--set-types core expansion` in `main.py` overrides `config.toml`; use it
in every `main.py` command. To go back to all sets, set `set_types = []`.

---

## Configuration (`config.toml`)

All scripts take `--config PATH` (default `config.toml`). Command-line options
**override** the file; the file overrides the built-in defaults. Relative paths
are relative to the folder of `config.toml`.

### `[paths]`

| Key | Default | Meaning |
|-----|---------|---------|
| `data_dir` | `data` | Root of the generated data |
| `products_dir` | `data/cards` | Phase 1 output: one CSV per set |
| `expansions_file` | `data/expansions/all_expansions.csv` | Catalog of sets (code, name, release date, set type...) |
| `variability_dir` | `data/variability` | Phase 2 output: one JSON per set |
| `comprehensive_rules_path` | `data/rules/MagicCompRules 20261106.txt` | Official rules text: keywords, rule excerpts for `doc`. Downloaded if missing |
| `taxonomy_path` | `data/rules/taxonomy.json` | Card types, supertypes, subtypes. Generated from the rules file |
| `uvl_template_path` | `uvl_models/templates/mtg_card.uvl` | Expert template of the feature model |
| `uvl_output_dir` | `uvl_models/generated` | Phase 3 output: the `.uvl` models |
| `reports_dir` | `data/reports` | Timings, validation results, audits, Phase 3 settings |
| `analysis_dir` | `data/analysis` | Phase 4 output: CSVs, figures |
| `comparison_analysis_dir` | `data/all_sets/analysis` | Phase 4 output of the complete catalog, compared with `analysis_dir` in RQ5 |

### `[rules]` — version of the Comprehensive Rules

| Key | Default | Meaning |
|-----|---------|---------|
| `url` | 6 November 2026 version | Official TXT file, downloaded by the first phase that needs it (normally Phase 2) if `comprehensive_rules_path` does not exist |

The version is fixed so that runs are reproducible. To use a newer one, copy its TXT link from
<https://magic.wizards.com/en/rules> into `url` and change the file name in
`comprehensive_rules_path`; the taxonomy is generated again automatically. Then run
Phases 2-4 again.

### `[scope]` — which sets Phases 2-4 analyse

| Key | Default | Meaning |
|-----|---------|---------|
| `set_types` | `[]` (all) | Only sets of these Scryfall types: `core`, `expansion`, `masters`, `commander`, `promo`, `alchemy`, `box`, `funny`, `duel_deck`, `masterpiece`, `draft_innovation`... Overridden by `--set-types`. |
| `released_until` | `""` (no limit) | Leave out sets released after this date (`"2026-12-23"`). Scryfall lists announced sets with only their previewed cards. The date is fixed, so results do not change with the day of the run: **update it after a new download**, in both config files. |

Phase 1 always downloads every set (minus `[scryfall] exclude_set_types`), so changing
the scope never needs a new download. A filtered run **deletes** the JSON/UVL files of
the other types from the output folders. Steps and details:
[All sets, or only `core` and `expansion`?](#all-sets-or-only-core-and-expansion)

### `[feature_model]` — which variation points appear in the models

| Key | Default | Meaning |
|-----|---------|---------|
| `include_categories` | `["functional"]` | Kinds of variability to model: `functional` (affects how the game is played), `collection` (rarity), `presentation` (border, watermark, ability words) |
| `exclude_features` | `[]` | Features to leave out, **at any level**, by name. Excluding one removes its whole subtree and every constraint that mentioned it. See `phase3_featuremodel.py --list-features`. |

Examples: `["Layout", "Color Identity"]`, `["Replacement Effects", "Supertypes"]`,
`["Text Rules"]`. A name that never matches any feature is reported (typo check).
Phase 3 saves the settings it used in `reports/phase3_settings.json` and Phase 4 reads
them, so the cumulative models of the analysis have the same scope.

*Ability words* are not functional (rule 207.2c: "no special rules meaning"), so
they only appear when `"presentation"` is included.

### `[scryfall]` — Phase 1 data source

| Key | Default | Meaning |
|-----|---------|---------|
| `source` | `"bulk"` | `"bulk"`: Scryfall's daily bulk file (recommended by Scryfall for large downloads, no rate limit). `"api"`: one paginated `/cards/search` per set (2 requests/s). |
| `user_agent` | `"MTGVariability/1.0 (academic research)"` | Sent with every request; Scryfall blocks generic ones |
| `contact` | `""` | E-mail or URL appended to the User-Agent. **Fill it in.** |
| `bulk_type` | `"default_cards"` | `default_cards` (every print) or `all_cards` (every language) |
| `cache_dir` | `data/scryfall` | Where the bulk file and its per-set split are cached |
| `bulk_max_age_hours` | `24` | The cached bulk file is downloaded again when older than this |
| `search_delay_seconds` | `0.5` | Pause between `/cards/search` calls (Scryfall limit: 2/s; lower values are rejected) |
| `request_delay_seconds` | `0.1` | Pause between other API calls (limit: 10/s; lower values are rejected) |
| `include_extras` | `true` | API mode: planes, schemes, vanguards... |
| `include_tokens` | `false` | Keep tokens, emblems and art-series cards (not game cards) |
| `include_digital` | `true` | Keep Arena/MTGO-only cards |
| `exclude_set_types` | `["token", "memorabilia"]` | Sets of these types are not downloaded at all |
| `languages` | `[]` (any) | e.g. `["en"]` |

### `[inspection]` and `[logging]`

| Key | Default | Meaning |
|-----|---------|---------|
| `[inspection] inspect_reports`, `print_reports` | `false` | Flags read by the legacy inspection helpers (`main_*.py`); the pipeline scripts ignore them |
| `[logging] level` | `"INFO"` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `[logging] file` | `""` | Also write the log to this file |

---

## Scripts and options

Every phase shows how much is done: `(21/144, 14%) LEA: ...`. The percentage counts sets (or
models, cards, figures), not time: recent sets are larger, and the global model, which goes
last, is the slowest.

### `phase1_download.py` — download from Scryfall

| Option | Meaning |
|--------|---------|
| `--source {bulk,api}` | Override `[scryfall] source` |
| `--sets CODE [CODE ...]` | Only these set codes (e.g. `LEA 2ED`) |
| `--limit-sets N` | Only the first N sets (chronological): quick trial |
| `--refresh` | Download again even if the CSV exists (already-downloaded sets are skipped otherwise) |

Sets are ordered by release date (ties by code) and numbered `0001`,
`0002`... Tokens/memorabilia sets and token/emblem/art-series cards are excluded by default.
One row per printing, including Scryfall columns such as `keywords`,
`oracle_id`, `type_line_full`, `set_type`, `defense` and `color_indicator`. For multi-face
cards the type, mana cost, power/toughness and colors come from the card or, if it has none,
from the **front face** (only split cards combine the cost of both halves); `text` joins the Oracle text of every face.

### `phase2_variability.py [EXPANSION] [--all]` — variation points

| Option | Meaning |
|--------|---------|
| `EXPANSION` | A set code (e.g. `LEA`) to process just that set |
| `--all` | All sets; also **removes stale JSON files** of sets no longer in the catalog |
| `--set-types TYPE ...` | Only sets of these types (overrides `[scope]`) |

Extracts, per set: type line (types, supertypes, subtypes), mana cost components, mana value,
colors, color identity, color indicator, layout, power/toughness (integers, halves, symbols),
loyalty, defense, hand/life modifier, and the rules text (keywords, ability words and the
triggered, activated, static, replacement and spell abilities with their patterns), plus
rarity/border/watermark as non-functional points.

### `phase3_featuremodel.py` — feature models

| Option | Meaning |
|--------|---------|
| `--expansion CODE` | Only this set (no global model) |
| `--set-types TYPE ...` | Only these set types; the global model is built from them only |
| `--include-categories CAT ...` | `functional`, `collection`, `presentation` (overrides `[feature_model]`) |
| `--exclude-features NAME ...` | Leave these features out (overrides `[feature_model]`; give none to clear) |
| `--list-features` | Print the names that can be excluded and exit |
| `--no-outliers` | Do not model numeric outliers apart (one Integer from the minimum to the maximum) |
| `--outlier-k K` | Tukey fence multiplier for outliers (default 3) |
| `--no-compact` | One block per relation in the UVL (default: compact) |
| `--no-doc` | Do not write the `doc` attribute |
| `--no-rule` | Do not write `rule` (and therefore not `doc`) |
| `--verify-read` | Read every written file back with `UVLReader` and fail on any message |
| `--validate` | After building, check with the Z3 plugin that each model accepts the observed cards |
| `--validate-only` | Do not rebuild: validate the existing `.uvl` files |
| `--validate-sample N` | Validate only ~N evenly spaced cards per set (faster) |
| `--index-range A B` | With `--validate-only`: only sets whose order is between A and B |
| `--global-only` | With `--validate-only`: only the global model |
| `--global-cards N` | Cards per set used to validate the global model (default 1) |

Writes `NNNN-CODE.uvl`, `ALL_EXPANSIONS.uvl`, `reports/phase3_timings.csv`,
`reports/phase3_validation.csv` and `reports/phase3_settings.json`. UVL files are pure ASCII.

### `phase4_analysis.py` — analysis datasets

| Option | Meaning |
|--------|---------|
| `--set-types TYPE ...` | Only these set types (overrides `[scope]`) |
| `--cumulative-step N` | Build the *cumulative* model (union of sets 1..k) every N sets. `1` = exact but slow (~20 min); `0` = skip |
| `--z3-limit N` | Count variation points up to N configurations with the Z3 plugin (it enumerates ~200/s; `0` disables) |
| `--card-level` | Also write `cards.csv` (one row per card) |
| `--limit N` | Only the first N sets |

### `phase4_analyzability.py` — cost of the automated analyses (RQ4)

Times, for each set model and the global one: reading, structural count, translation to Z3,
satisfiability, check of a card, core and dead features, and false-optional features. It also
times the enumeration of the small variation points. It takes about ten minutes; close other
programs, because it measures time.

| Option | Meaning |
|--------|---------|
| `--limit N` | Only the first N sets (and the global model) |
| `--repeat N` | Repetitions of the fast analyses; the median is kept (default 3) |
| `--cards N` | Cards checked per model (default 5) |
| `--enumerate-up-to N` | Enumerate variation points with up to N configurations (default 2000) |

### `phase4_plots.py` — figures

| Option | Meaning |
|--------|---------|
| `--rq RQ1 ...` | Only the figures of these research questions (default: all) |
| `--x {year,order}` | X axis: release year (default) or Phase 1 order |
| `--min-cards N` | Hide sets with fewer cards in per-set plots |
| `--formats FMT ...` | `svg`, `pdf`, `png` (default `svg pdf`) |

Files are named after their question (`rq1_top_level_space.pdf`). Every figure has its
explanation printed under it; `figures/captions.md` groups them by question, with a brief answer.

### `build_site.py` — static web app

| Option | Meaning |
|--------|---------|
| `--output DIR` | Output folder (default `docs`) |
| `--no-trees` | Skip the per-set feature trees (much smaller site); existing ones are deleted |

Open `docs/index.html` (or `python -m http.server -d docs`). There is one section per research
question, with a direct link (`docs/index.html#rq1` ... `#rq5`), a brief answer computed from
the data and its charts; and an explorer of sets, variation points and feature models. Every
chart has a table with its data and can be exported as SVG and PDF.

Questions, answers and the charts of each one are defined in
`mtg_variability/analysis/research_questions.py`; titles and explanations of the charts, in
`mtg_variability/analysis/dictionary.py`. The figures and the web app read both.

### `main.py` — run several phases

| Option | Meaning |
|--------|---------|
| `--phases 1 2 3 4` | Phases to run (default `2 3`; phase 1 needs the network) |
| `--set-types TYPE ...` | Restrict phases 2-4 |
| `--validate` | After phase 3, run the Z3 validation |

### Helper scripts (`scripts/`)

| Script | Purpose |
|--------|---------|
| `dataset_stats.py [--csv FILE]` | How many sets, printings, Oracle cards and distinct names were downloaded, by set type and year |
| `audit_mechanics.py [--limit N]` | Which Scryfall keywords, card types and subtypes the pipeline does **not** recognise, and the share of ability lines falling in "Other" buckets per year |
| `benchmark_cardinality_groups.py [SIZES...]` | Time the Z3 translation of `[a..b]` groups (decides `RELAX_LARGE_GROUPS`) |

The `main_*.py` files in the root (inspector, profiler, report...) are inspection helpers
inherited from the original project; they are not part of the pipeline.

---

## Outputs

| Location | Content |
|----------|---------|
| `data/cards/*.csv` | Cards of each set |
| `data/expansions/all_expansions.csv` | Catalog of sets |
| `data/variability/*.json` | Variation points per set |
| `uvl_models/generated/*.uvl` | Feature models |
| `data/reports/phase*_timings.csv` | Elapsed time of every step (measured with `utils.Timer`) |
| `data/reports/phase3_validation.csv` | Cards checked / accepted per model (Z3) |
| `data/reports/audit_*.csv` | Output of `audit_mechanics.py` |
| `data/analysis/expansions.csv` | One row per set: cards, distinct configurations, novelty, card complexity, model size, **exact model space**, % observed, cumulative model |
| `data/analysis/variation_points.csv` | Per variation point: space (structural and Z3), observed configurations, % |
| `data/analysis/variation_point_evolution.csv`, `top_level_space.csv`, `feature_first_seen.csv` | Evolution and breakdowns |
| `data/analysis/configuration_frequency.csv`, `configuration_size.csv`, `feature_usage.csv` | How the cards are distributed over the space (RQ2) |
| `data/analysis/features_by_point.csv` | Boolean, Integer and abstract features of each characteristic (RQ1) |
| `data/analysis/analyzability.csv`, `enumeration.csv` | Times of the automated analyses (RQ4) |
| `data/all_sets/`, `uvl_models/generated_all_sets/` | The same outputs for the complete catalog (RQ5) |
| `data/analysis/data_dictionary.csv` | Meaning of **every column** of the files above |
| `data/analysis/figures/` | Figures and `captions.md` |
| `docs/` | Static web app, published with GitHub Pages (generated: do not edit) |

Configuration-space sizes are exact integers (`model_space`) plus a readable `a x 10^b`
form and their `log10`. The structural count is an **upper bound**: cross-tree constraints
are not applied. The Z3 plugin counts small points *with* their constraints and checks the
counter.

## What a model contains

```
MTG Card
  Type Line          supertypes / card types / subtypes (rule 205)
  Mana Value         Integer (+ optional "Half"; outliers as an alternative that lists the observed values)
  Layout, Colors, Color Identity
  [Mana Cost]        one Integer per component (Generic, White, ... Hybrid)
  [Color Indicator]  (204)
  [PowerToughness]   Integer + optional Half, or alternatives: Star, 1 Plus Star, 7 Minus Star...
  [Loyalty] [Defense] [Hand Modifier] [Life Modifier]   (209-212; tied to Planeswalker, Battle, Vanguard)
  [Text Rules]       keyword abilities and, per category (triggered / activated / static /
                     replacement / spell): a count plus groups of patterns. Abilities with a
                     number have bounded Integer children: "... Value" (Scry 3, draw two
                     cards), "... Mana Value" (Ward {2}), "... Power/Toughness Modifier" (+2/-1)
  [Rarity, Border, Watermark]   only with the matching categories included
```

Features carry `gameplay` (true/false), `rule` (Comprehensive Rules number) and `doc` (the
official excerpt of that rule). A characteristic that no card of the set has (e.g. `Loyalty` in
Alpha) is not in its model. Cross-tree constraints are derived from the rules (mana
value vs. cost, creature => power/toughness, planeswalker <=> loyalty, battle <=> defense,
lands have no mana cost, colors enter the color identity, shared subtypes...).

## Recipes

```bash
# Only "expansion" sets, lean models, everything checked
python main.py --phases 2 3 4 --set-types expansion --validate

# Models without documentation attributes, for a smaller file
python phase3_featuremodel.py --no-doc --no-rule

# Leave out the rules text and the layout
python phase3_featuremodel.py --exclude-features "Text Rules" Layout

# Re-validate a few cards per set without rebuilding
python phase3_featuremodel.py --validate-only --validate-sample 10 --index-range 1 300

# How up to date is the vocabulary?
python scripts/audit_mechanics.py
```

## Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| Scryfall HTTP 403/429 | Missing/generic User-Agent, or too many requests: set `[scryfall] contact`; the client already waits 30 s after a 429 |
| `no download link ... found for bulk type` | Scryfall changed its bulk-data format: the message lists the fields received |
| `UVLReader` errors reading a model | Use the pinned Flamapy; the files are ASCII, so an encoding problem would be on the reading side |
| Z3 never finishes translating a model | Old flamapy-z3 with a large `[a..b]` group: upgrade it, or set `RELAX_LARGE_GROUPS = True` in `variation_points/cardinality.py` |
| A set type filter finds nothing | The catalog has no `type` column (incomplete or outdated): re-run Phase 1 |
| Strange or missing new mechanics | Use a newer rules version ([`[rules]`](#rules--version-of-the-comprehensive-rules)); check with `scripts/audit_mechanics.py` |

## Project layout

```
phase1_download.py … phase4_plots.py, build_site.py, main.py   entry points
config.toml, config_all_sets.toml     main study and complete catalog (RQ5)
mtg_variability/
  extraction/        Phase 1: ports, Scryfall adapters (api, bulk), CSV persistence
  variability/       Phase 2: extractors (Strategy + registry), text_rules/ classifier, taxonomy
  feature_model/     Phase 3: builder, variation_points/, constraints/, integration, merging,
                     naming, settings, validation, uvl_text
  analysis/          Phase 4: counting, observed space, audit, Z3 counting, dictionary,
                     research questions
  rules/             Comprehensive Rules: download, parser
  utils/             Timer, timing reports, file naming, set types
uvl_models/templates/mtg_card.uvl     expert template
webapp/               sources of the static web app
scripts/              helper scripts
tests/                unit and integration tests
doc/DESIGN_DECISIONS.md               design decisions and rationale
```
