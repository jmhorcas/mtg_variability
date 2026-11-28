
"""Phase 3: feature model construction and integration."""

from __future__ import annotations

import argparse
import itertools
import logging
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from flamapy.metamodels.fm_metamodel.transformations import (
    UVLReader,
    UVLWriter,
)

from mtg_variability.config import PipelineConfig
from mtg_variability.feature_model.builder import (
    DEFAULT_CATEGORIES,
    FeatureModelBuilder,
)
from mtg_variability.feature_model.documentation import RuleDocumenter
from mtg_variability.feature_model.merging import merge_specifications
from mtg_variability.feature_model.outliers import NoOutliers, TukeyOutlierPolicy
from mtg_variability.rules import ComprehensiveRules
from mtg_variability.variability.text_rules import TextRuleClassifier
from mtg_variability.feature_model.specification_loader import (
    SpecificationLoader,
)


logger = logging.getLogger(__name__)


def run_phase3(
    config_path: str | Path = "config.toml",
    expansion_code: str | None = None,
    included_categories: Sequence[str] = DEFAULT_CATEGORIES,
    validate: bool = False,
    outlier_policy=None,
) -> list[Path]:
    """Run Phase 3 for one expansion or for all available expansions."""
    config = PipelineConfig.from_toml(config_path)
    config.ensure_directories()

    if hasattr(config, "configure_logging"):
        config.configure_logging()

    loader = SpecificationLoader(config.variability_dir)

    logger.info("Loading feature model template: %s", config.uvl_template_path)
    template_model = UVLReader(str(config.uvl_template_path)).transform()

    documenter = None
    if config.comprehensive_rules_path is not None:
        documenter = RuleDocumenter(
            ComprehensiveRules.from_file(config.comprehensive_rules_path)
        )

    builder = FeatureModelBuilder(
        template_model,
        included_categories=included_categories,
        documenter=documenter,
        outlier_policy=outlier_policy,
    )
    output_paths: list[Path] = []

    if expansion_code is not None:
        logger.info("Building feature model for expansion %s", expansion_code)

        specification = loader.load_expansion(expansion_code)
        feature_model = builder.build(specification)

        output_path = _output_path(config.uvl_output_dir, expansion_code)
        _write_feature_model(feature_model, output_path)
        output_paths.append(output_path)

        return output_paths

    specifications = _load_all_specifications(loader)

    if not specifications:
        logger.warning("No variability specifications were found.")
        return output_paths

    for specification in specifications:
        code = specification.get("expansion_code")

        if not isinstance(code, str) or not code.strip():
            raise ValueError(
                "Every variability specification must have an expansion_code."
            )

        logger.info("Building feature model for expansion %s", code)

        feature_model = builder.build(specification)
        output_path = _output_path(config.uvl_output_dir, code)

        _write_feature_model(feature_model, output_path)
        output_paths.append(output_path)

    logger.info("Building global feature model.")

    global_specification = merge_specifications(specifications)
    global_model = builder.build(global_specification)

    global_path = _output_path(config.uvl_output_dir, "ALL_EXPANSIONS")
    _write_feature_model(global_model, global_path)
    output_paths.append(global_path)

    return output_paths


def validate_outputs(
    config: PipelineConfig,
    paths: Sequence[Path],
    global_cards_per_expansion: int = 5,
) -> bool:
    """Check that every model covers the observed cards (see validation)."""
    from mtg_variability.feature_model.validation import (
        check_coverage,
        read_cards,
    )

    rules = ComprehensiveRules.from_file(config.comprehensive_rules_path)
    classifier = TextRuleClassifier(
        rules.keyword_abilities(), rules.keyword_actions()
    )

    ok = True
    for path in paths:
        code = path.stem
        model = UVLReader(str(path)).transform()
        codes = (
            [p.stem for p in paths if p.stem != code]
            if code == "ALL_EXPANSIONS"
            else [code]
        )
        for expansion in codes:
            csv_files = sorted(config.products_dir.glob(f"*-{expansion}-*.csv"))
            if not csv_files:
                logger.warning("No CSV found for %s; skipping.", expansion)
                continue
            cards = read_cards(csv_files[0])
            if code == "ALL_EXPANSIONS":
                # The global model is large: sample a few cards per expansion.
                cards = itertools.islice(cards, global_cards_per_expansion)
            report = check_coverage(model, cards, classifier=classifier)
            logger.info(
                "%s covers %s: %d/%d cards %s",
                code, expansion, report.accepted, report.total,
                report.rejected_examples[:5] or "",
            )
            if report.accepted != report.total:
                logger.warning("UNCOVERED %s in %s", report.rejected_examples, code)
            ok = ok and report.accepted == report.total
    return ok


def _load_all_specifications(
    loader: SpecificationLoader,
) -> list[Mapping[str, Any]]:
    """Load all expansion specifications."""
    specifications = loader.load_all()

    if isinstance(specifications, Mapping):
        values = list(specifications.values())
    elif isinstance(specifications, Sequence) and not isinstance(
        specifications, (str, bytes)
    ):
        values = list(specifications)
    else:
        raise TypeError(
            "SpecificationLoader.load_all() must return a mapping "
            "or a sequence of specifications."
        )

    for specification in values:
        if not isinstance(specification, Mapping):
            raise ValueError("Loaded specifications must be JSON objects.")

    return values


def _output_path(output_dir: Path, name: str) -> Path:
    """Build an output path for an expansion."""
    if not name or Path(name).name != name:
        raise ValueError(f"Invalid expansion code: {name!r}")

    return output_dir / f"{name}.uvl"


def _write_feature_model(feature_model: Any, output_path: Path) -> None:
    """Serialize a feature model to UVL."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    uvl_writer = UVLWriter(
        path=str(output_path),
        source_model=feature_model,
    )
    uvl_writer.set_compact_relations(True)
    uvl_writer.transform()

    logger.info("Feature model written to %s", output_path)


def main() -> None:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(
        description="Build MTG feature models from variability specifications."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config.toml"),
        help="Pipeline configuration file.",
    )
    parser.add_argument(
        "--expansion",
        type=str,
        default=None,
        help="Build only the specified expansion.",
    )

    parser.add_argument(
        "--no-outliers",
        action="store_true",
        help="Do not model numeric outliers apart (single Integer per value).",
    )
    parser.add_argument(
        "--outlier-k",
        type=float,
        default=3.0,
        help="Tukey fence multiplier used to detect outliers (default 3).",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Check with Z3 that each model accepts every observed card.",
    )
    parser.add_argument(
        "--include-categories",
        nargs="+",
        default=list(DEFAULT_CATEGORIES),
        help="Variability categories to model (functional, collection, ...).",
    )

    args = parser.parse_args()

    paths = run_phase3(
        config_path=args.config,
        expansion_code=args.expansion,
        included_categories=args.include_categories,
        outlier_policy=(
            NoOutliers() if args.no_outliers else TukeyOutlierPolicy(k=args.outlier_k)
        ),
    )

    if args.validate:
        config = PipelineConfig.from_toml(args.config)
        raise SystemExit(0 if validate_outputs(config, paths) else 1)


if __name__ == "__main__":
    main()
