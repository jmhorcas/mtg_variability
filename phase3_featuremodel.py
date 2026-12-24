"""Phase 3: build one UVL feature model per expansion plus a global one.

Examples::

    python phase3_featuremodel.py                       # all expansions
    python phase3_featuremodel.py --expansion LEA --validate
    python phase3_featuremodel.py --no-doc --no-rule    # lean models
    python phase3_featuremodel.py --no-outliers
"""

from __future__ import annotations

import argparse
import io
import itertools
import logging
import contextlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from flamapy.metamodels.fm_metamodel.transformations import UVLReader, UVLWriter

from mtg_variability.config import PipelineConfig
from mtg_variability.feature_model.builder import (
    DEFAULT_CATEGORIES,
    FeatureModelBuilder,
)
from mtg_variability.feature_model.documentation import RuleDocumenter
from mtg_variability.feature_model.merging import merge_specifications
from mtg_variability.feature_model.settings import FeatureModelSettings
from mtg_variability.feature_model.outliers import (
    NoOutliers,
    default_outlier_policy,
    OutlierPolicy,
)
from mtg_variability.feature_model.specification_loader import SpecificationLoader
from mtg_variability.rules.source import load_rules
from mtg_variability.utils.expansion_files import find_prefixed, indexed_name
from mtg_variability.utils.progress import progress, tracked
from mtg_variability.utils.set_types import allowed_codes
from mtg_variability.utils.reporting import TimingReport
from mtg_variability.variability.text_rules import TextRuleClassifier

logger = logging.getLogger(__name__)

GLOBAL_NAME = "ALL_EXPANSIONS"


@dataclass
class Phase3Options:
    """User-selectable behaviour of Phase 3."""

    expansion_code: str | None = None
    included_categories: Sequence[str] | None = None     # None: [feature_model] of config.toml
    exclude_features: Sequence[str] | None = None         # None: [feature_model] of config.toml
    outlier_policy: OutlierPolicy | None = None
    compact_relations: bool = True
    include_doc: bool = True
    include_rule: bool = True
    verify_read: bool = False
    validate: bool = False
    validate_sample: int | None = None      # cards per expansion (None = all)
    validate_only: bool = False             # do not rebuild, validate existing files
    index_range: tuple[int, int] | None = None
    set_types: Sequence[str] | None = None   # None: [scope] set_types of config.toml
    report: TimingReport = field(default_factory=TimingReport)

    @property
    def stripped_attributes(self) -> tuple[str, ...]:
        # ``doc`` is the excerpt of ``rule``: without rule there is no doc.
        names = []
        if not self.include_doc or not self.include_rule:
            names.append("doc")
        if not self.include_rule:
            names.append("rule")
        return tuple(names)


def run_phase3(
    config_path: str | Path = "config.toml",
    options: Phase3Options | None = None,
) -> list[Path]:
    """Run Phase 3 for one expansion or for all available expansions."""
    options = options or Phase3Options()
    report = options.report
    config = PipelineConfig.from_toml(config_path)
    config.ensure_directories()
    config.configure_logging()

    loader = SpecificationLoader(config.variability_dir)
    template_model = UVLReader(str(config.uvl_template_path)).transform()

    documenter = None
    if config.comprehensive_rules_path is not None and options.include_rule:
        documenter = RuleDocumenter(load_rules(config))

    settings = FeatureModelSettings.resolve(config, options.included_categories, options.exclude_features)
    settings.save(config)
    logger.info("Feature model scope: categories=%s, excluded features=%s",
                list(settings.included_categories), list(settings.exclude_features) or "none")

    builder = FeatureModelBuilder(
        template_model,
        included_categories=settings.included_categories,
        exclude_features=settings.exclude_features,
        documenter=documenter,
        outlier_policy=options.outlier_policy,
        strip=options.stripped_attributes,
    )

    output_paths: list[Path] = []

    if options.expansion_code is not None:
        specifications = [loader.load_expansion(options.expansion_code)]
    else:
        with report.measure("phase3", "all", "load_specifications"):
            specifications = _as_list(loader.load_all())

    allowed = allowed_codes(
        config.expansions_file, config.set_types if options.set_types is None else options.set_types, config.released_until
    )
    if allowed is not None:
        specifications = [s for s in specifications if _expansion_code(s).upper() in allowed]

    if not specifications:
        logger.warning("No variability specifications were found.")
        return output_paths

    total = len(specifications) + (options.expansion_code is None)      # + the global model
    for number, specification in enumerate(specifications, start=1):
        code = _expansion_code(specification)
        output_paths.append(
            _build_and_write(
                builder, specification, code,
                indexed_name(specification.get("expansion_index"), code, "uvl"),
                config, options, progress(number, total),
            )
        )

    if options.expansion_code is None:
        with report.measure("phase3", GLOBAL_NAME, "merge"):
            merged = merge_specifications(specifications)
        output_paths.append(
            _build_and_write(builder, merged, GLOBAL_NAME, f"{GLOBAL_NAME}.uvl", config, options, progress(total, total))
        )

    if builder.unmatched_exclusions:
        logger.warning(
            "exclude_features never matched a feature (typo? see --list-features): %s",
            sorted(builder.unmatched_exclusions),
        )

    if options.expansion_code is None:
        from mtg_variability.utils.expansion_files import prune_stale

        removed = prune_stale(config.uvl_output_dir, "uvl", {p.name for p in output_paths})
        if removed:
            logger.info("Removed %d stale models (not in the current catalog)", len(removed))

    report_path = report.write_csv(config.reports_dir / "phase3_timings.csv")
    logger.info(
        "Phase 3 timings: build %.1fs, write %.1fs (%s)",
        report.total("phase3", "build"), report.total("phase3", "write"), report_path,
    )
    return output_paths


def _build_and_write(
    builder: FeatureModelBuilder,
    specification: Mapping[str, Any],
    code: str,
    file_name: str,
    config: PipelineConfig,
    options: Phase3Options,
    done: str,
) -> Path:
    report = options.report

    with report.measure("phase3", code, "build"):
        model = builder.build(specification)

    path = config.uvl_output_dir / file_name
    with report.measure("phase3", code, "write", features=len(model.get_features())):
        write_feature_model(model, path, compact=options.compact_relations)

    if options.verify_read:
        with report.measure("phase3", code, "verify_read"):
            problems = read_problems(path)
        if problems:
            raise ValueError(f"{path.name} is not readable by UVLReader: {problems}")

    logger.info("%s Feature model written to %s", done, path)
    return path


def write_feature_model(model: Any, path: Path, compact: bool = True) -> None:
    """Serialize a model to UVL (compact relations, pure ASCII)."""
    path.parent.mkdir(parents=True, exist_ok=True)

    writer = UVLWriter(path=str(path), source_model=model)
    writer.set_compact_relations(compact)
    writer.transform()

    # Any non-ASCII byte would break readers that use a locale encoding.
    raw = path.read_bytes()
    if not raw.isascii():
        bad = sorted({chr(b) for b in raw if b > 127})[:5]
        raise ValueError(f"{path.name} contains non-ASCII characters: {bad}")


def read_problems(path: Path) -> str:
    """Return lexer/parser messages produced when reading ``path`` ('' if clean)."""
    logging.disable(logging.CRITICAL)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stderr(buffer):
            UVLReader(str(path)).transform()
    except Exception as error:  # noqa: BLE001 - report any reader failure
        return f"{type(error).__name__}: {buffer.getvalue()[:200]}"
    finally:
        logging.disable(logging.NOTSET)
    return buffer.getvalue()[:200].strip()


def validate_outputs(
    config: PipelineConfig,
    paths: Sequence[Path],
    global_cards_per_expansion: int = 5,
    report: TimingReport | None = None,
    sample: int | None = None,
    set_types: Sequence[str] | None = None,
) -> bool:
    """Check with the Z3 plugin that every model covers the observed cards.

    Results are merged into ``reports_dir/phase3_validation.csv`` (one row per
    model and expansion checked) so Phase 4 can report coverage percentages.
    ``set_types`` must be the filter the models were built with (``None``: the
    ``[scope]`` of config.toml): the global model only covers those sets.
    """
    from flamapy.metamodels.z3_metamodel.operations import Z3Satisfiable

    from mtg_variability.feature_model.validation import check_coverage, read_cards
    from mtg_variability.feature_model.z3_translation import to_z3
    from mtg_variability.utils.expansion_files import split_stem

    report = report or TimingReport()
    rules = load_rules(config)
    classifier = TextRuleClassifier.from_rules(rules)
    # codes of the expansions in scope (from the Phase 1 CSV names): the global
    # model is checked against a few cards of each of them.
    all_codes = sorted(
        {csv_path.name.split("-")[1] for csv_path in config.products_dir.glob("????-*-*.csv")}
    )
    allowed = allowed_codes(config.expansions_file, config.set_types if set_types is None else set_types, config.released_until)
    if allowed is not None:
        all_codes = [code for code in all_codes if code.upper() in allowed]

    results: list[dict[str, Any]] = []
    ok = True
    for number, path in enumerate(paths, start=1):
        done = progress(number, len(paths))
        index, code = split_stem(path.stem)
        with report.measure("phase3", code, "read_uvl"):
            model = UVLReader(str(path)).transform()
        with report.measure("phase3", code, "z3_satisfiable"):
            satisfiable = bool(Z3Satisfiable().execute(to_z3(model)).get_result())
        targets = all_codes

        if code == GLOBAL_NAME:
            # translate the (large) global model to Z3 once, check all sampled cards together
            cards = []
            for expansion in targets:
                csv_files = sorted(config.products_dir.glob(f"*-{expansion}-*.csv"))
                if csv_files:
                    cards.extend(itertools.islice(read_cards(csv_files[0]), global_cards_per_expansion))
            # the slowest model by far: report its cards too
            groups = [(GLOBAL_NAME, tracked(cards, "cards checked in the global model", logger.info))]
        else:
            csv_files = sorted(config.products_dir.glob(f"*-{code}-*.csv"))
            if not csv_files:
                logger.warning("%s No CSV found for %s; skipping.", done, code)
                continue
            cards = list(read_cards(csv_files[0]))
            if sample:
                cards = cards[:: max(1, len(cards) // sample)]
            groups = [(code, cards)]

        for expansion, cards in groups:
            with report.measure("phase3", code, "validate", against=expansion):
                result = check_coverage(model, cards, classifier=classifier)
            logger.info(
                "%s Validation: %s covers %s: %d of %d cards %s",
                done, code, expansion, result.accepted, result.total, result.rejected_examples[:5] or "",
            )
            if result.accepted != result.total:
                logger.warning("UNCOVERED %s in %s", result.rejected_examples, code)
            ok = ok and result.accepted == result.total and satisfiable
            results.append({
                "expansion_code": code, "against": expansion, "cards_checked": result.total,
                "cards_accepted": result.accepted, "model_satisfiable": satisfiable,
                "uncovered_examples": "; ".join(result.rejected_examples[:5]),
            })

    _merge_validation_csv(config.reports_dir / "phase3_validation.csv", results)
    return ok


VALIDATION_FIELDS = (
    "expansion_code", "against", "cards_checked", "cards_accepted",
    "model_satisfiable", "uncovered_examples",
)


def _merge_validation_csv(path: Path, results: list[dict[str, Any]]) -> None:
    """Update the validation report keeping rows of models not re-checked."""
    import csv

    existing: dict[tuple[str, str], dict[str, Any]] = {}
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                existing[(row["expansion_code"], row["against"])] = row
    for row in results:
        existing[(row["expansion_code"], row["against"])] = row
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=VALIDATION_FIELDS)
        writer.writeheader()
        writer.writerows(existing.values())


def list_features(config: PipelineConfig) -> int:
    """Print the names usable in ``exclude_features``."""
    template = UVLReader(str(config.uvl_template_path)).transform()
    print("Top-level features of the template (gameplay flag):")
    for child in template.root.get_children():
        flag = next((a.default_value for a in child.get_attributes() if a.name == "gameplay"), "?")
        print(f"  {child.name:<20} gameplay={flag}")
    model_path = config.uvl_output_dir / f"{GLOBAL_NAME}.uvl"
    if model_path.is_file():
        from mtg_variability.analysis.points import collect_points

        model = UVLReader(str(model_path)).transform()
        print("\nVariation points inside the models (global model):")
        for point in collect_points(model, max_depth=3):
            print(f"  {'  ' * (point.depth - 1)}{point.name}")
    else:
        print("\n(run Phase 3 once to list the points inside Text Rules, Type Line...)")
    return 0


def existing_models(config: PipelineConfig, index_range: tuple[int, int] | None = None) -> list[Path]:
    """Already generated ``.uvl`` files, optionally restricted by expansion order."""
    from mtg_variability.utils.expansion_files import split_stem

    paths = []
    for path in sorted(config.uvl_output_dir.glob("*.uvl")):
        index, _ = split_stem(path.stem)
        if index_range is None or index is None or index_range[0] <= index <= index_range[1]:
            if index is not None or index_range is None:
                paths.append(path)
    return paths


def _as_list(specifications: Any) -> list[Mapping[str, Any]]:
    values = list(specifications.values()) if isinstance(specifications, Mapping) else list(specifications)
    if not all(isinstance(v, Mapping) for v in values):
        raise ValueError("Loaded specifications must be JSON objects.")
    return values


def _expansion_code(specification: Mapping[str, Any]) -> str:
    code = specification.get("expansion_code")
    if not isinstance(code, str) or not code.strip():
        raise ValueError("Specification without a valid expansion_code.")
    return code


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build UVL feature models.")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument("--expansion", help="Only this expansion code (no global model).")
    parser.add_argument("--include-categories", nargs="+", default=None,
                        help="Variability categories to model (functional, collection, presentation). "
                             "Default: [feature_model] include_categories of config.toml.")
    parser.add_argument("--exclude-features", nargs="+", metavar="NAME", default=None,
                        help="Leave these features out of the models (any level, e.g. Layout "
                             "'Color Identity' 'Ability Words'). Default: [feature_model] exclude_features.")
    parser.add_argument("--list-features", action="store_true",
                        help="Print the feature names that can be excluded and exit.")
    parser.add_argument("--no-outliers", action="store_true",
                        help="Do not model numeric outliers apart.")
    parser.add_argument("--outlier-k", type=float, default=3.0,
                        help="Tukey fence multiplier (default 3).")
    parser.add_argument("--no-compact", action="store_true",
                        help="Do not use compact relations in the UVL output.")
    parser.add_argument("--no-doc", action="store_true",
                        help="Do not write the 'doc' attribute.")
    parser.add_argument("--no-rule", action="store_true",
                        help="Do not write the 'rule' attribute (this also drops 'doc').")
    parser.add_argument("--verify-read", action="store_true",
                        help="Read every written file back with UVLReader and fail on messages.")
    parser.add_argument("--set-types", nargs="+", metavar="TYPE",
                        help="Only sets of these Scryfall types (e.g. expansion core); the global "
                             "model is built from them only. Default: [scope] set_types.")
    parser.add_argument("--validate", action="store_true",
                        help="Check with Z3 that each model accepts every observed card.")
    parser.add_argument("--validate-sample", type=int, metavar="N",
                        help="Validate only ~N evenly spaced cards per expansion (faster).")
    parser.add_argument("--validate-only", action="store_true",
                        help="Do not rebuild models: validate the existing .uvl files.")
    parser.add_argument("--global-only", action="store_true",
                        help="With --validate-only: validate only the global model.")
    parser.add_argument("--global-cards", type=int, default=1,
                        help="Cards per expansion used to validate the global model (default 1).")
    parser.add_argument("--index-range", type=int, nargs=2, metavar=("FIRST", "LAST"),
                        help="With --validate-only: only expansions with Phase 1 order in this range.")
    args = parser.parse_args(argv)

    if args.list_features:
        return list_features(PipelineConfig.from_toml(args.config))

    options = Phase3Options(
        expansion_code=args.expansion,
        included_categories=args.include_categories,
        exclude_features=args.exclude_features,
        outlier_policy=NoOutliers() if args.no_outliers else default_outlier_policy(k=args.outlier_k),
        compact_relations=not args.no_compact,
        include_doc=not args.no_doc,
        include_rule=not args.no_rule,
        verify_read=args.verify_read,
        validate=args.validate or args.validate_only,
        validate_sample=args.validate_sample,
        validate_only=args.validate_only,
        index_range=tuple(args.index_range) if args.index_range else None,
        set_types=args.set_types,
    )
    if options.validate_only:
        config = PipelineConfig.from_toml(args.config)
        config.configure_logging()
        paths = (
            [config.uvl_output_dir / f"{GLOBAL_NAME}.uvl"]
            if args.global_only else existing_models(config, options.index_range)
        )
        good = validate_outputs(
            config, paths, global_cards_per_expansion=args.global_cards,
            report=options.report, sample=options.validate_sample, set_types=options.set_types,
        )
        options.report.write_csv(config.reports_dir / "phase3_validate_timings.csv")
        return 0 if good else 1
    paths = run_phase3(args.config, options)

    if args.validate:
        config = PipelineConfig.from_toml(args.config)
        good = validate_outputs(
            config, paths, report=options.report, sample=options.validate_sample, set_types=options.set_types,
        )
        options.report.write_csv(config.reports_dir / "phase3_timings.csv")
        return 0 if good else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
