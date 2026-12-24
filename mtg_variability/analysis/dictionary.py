"""Data dictionary and chart descriptions (single source of truth).

The same text is written to ``data_dictionary.csv``, shown in the web app and
used as caption of the figures, so the columns and charts are explained once.
"""

from __future__ import annotations

# ---------------------------------------------------------------- expansions.csv
EXPANSION_COLUMNS: tuple[tuple[str, str], ...] = (
    ("expansion_order", "Position of the expansion in Phase 1 order (release order of the catalog)."),
    ("expansion_code", "Official set code (e.g. LEA = Limited Edition Alpha)."),
    ("expansion_name", "Name of the expansion."),
    ("release_date", "Release date (YYYY-MM-DD), empty if unknown."),
    ("release_year", "Release year."),
    ("set_type", "Scryfall set type (core, expansion, masters, commander, promo...)."),
    # observed
    ("cards_in_expansion", "Number of printed cards (rows) of the expansion, reprints included."),
    ("distinct_card_names", "Number of different card names in the expansion."),
    ("new_card_names", "Card names that had not appeared in any earlier expansion."),
    ("distinct_configurations_observed", "Number of different configurations of the feature model among the cards of the expansion. Cards that the model cannot tell apart (e.g. every basic Plains) share one configuration and count once."),
    ("new_configurations", "Configurations of this expansion that no earlier expansion had (novelty)."),
    ("new_configurations_pct", "new_configurations as a percentage of the distinct configurations of the expansion: novelty regardless of the size of the expansion."),
    ("cumulative_distinct_configurations", "Distinct configurations observed in expansions 1..k (this one included)."),
    ("indistinguishable_cards_pct", "Percentage of the cards that repeat the configuration of another card of the same expansion: 100 * (1 - distinct configurations / cards)."),
    ("most_repeated_configuration_count", "How many cards of the expansion share the most frequent configuration (often basic lands)."),
    ("most_repeated_configuration_example", "A card with that most frequent configuration."),
    ("mean_features_per_card", "Average number of model features a card selects (variants, numeric values and counters): a measure of how complex a card is."),
    ("median_features_per_card", "Median of features selected per card."),
    ("p90_features_per_card", "90th percentile of features selected per card (complex end of the expansion)."),
    ("mean_text_features_per_card", "Average number of selected features that belong to the rules text (keywords, ability patterns)."),
    ("mean_abilities_per_card", "Average number of abilities per card (triggered, activated, static, replacement and spell abilities)."),
    ("mean_keywords_per_card", "Average number of different keyword abilities per card."),
    # model
    ("model_features", "Number of features of the feature model of this expansion."),
    ("model_abstract_features", "Of those, abstract (purely structural) features."),
    ("model_numeric_features", "Of those, Integer features."),
    ("model_constraints", "Cross-tree constraints of the model."),
    ("model_depth", "Depth of the feature tree."),
    ("new_model_features", "Features of this model that no earlier expansion's model had."),
    ("cumulative_model_features", "Features of the cumulative model (union of expansions 1..k)."),
    ("model_space", "Exact number of configurations of the feature model of this expansion (integer), with every constraint."),
    ("model_space_sci", "Same number written as a x 10^b."),
    ("model_space_log10", "log10 of model_space (exponent b): useful to plot numbers with hundreds of digits."),
    ("model_space_upper_bound", "Configurations allowed by the tree structure and the numeric domains alone (integer). The difference with model_space is what the cross-tree constraints remove."),
    ("model_space_upper_bound_sci", "Same number written as a x 10^b."),
    ("model_space_upper_bound_log10", "log10 of model_space_upper_bound."),
    ("observed_pct_of_model_space", "Share of the model's configuration space that is actually observed, in percent (a x 10^b %). Tiny by construction: the model is an abstraction that allows many unseen combinations."),
    ("model_features_used_pct", "Percentage of the concrete (non-abstract) features of the model that at least one card of the expansion uses."),
    ("cards_accepted_by_model_pct", "Percentage of the validated cards that are valid configurations of the model according to the Z3 plugin (from Phase 3 --validate; empty if not run)."),
    ("model_satisfiable_z3", "True if the Z3 plugin finds the model satisfiable (has at least one configuration)."),
    # cumulative model
    ("cumulative_model_space", "Exact configurations of the model built from the union of expansions 1..k (integer; empty when not computed for this k)."),
    ("cumulative_model_space_sci", "Same number written as a x 10^b."),
    ("cumulative_model_space_log10", "log10 of the cumulative model space."),
    ("cumulative_observed_pct_of_model_space", "Distinct configurations observed in 1..k as a percentage of the cumulative model space (a x 10^b %)."),
)

TOP_LEVEL_COLUMNS = (
    ("expansion_order", "Position of the expansion in Phase 1 order."),
    ("expansion_code", "Official set code."),
    ("release_year", "Release year."),
    ("variation_point", "Top-level variation point of the feature model (Type Line, Mana Cost, Text Rules...)."),
    ("model_space", "Exact number of configurations of that subtree on its own (integer), with the constraints internal to it."),
    ("model_space_log10", "log10 of model_space."),
    ("share_of_total_log10", "log10 of this point divided by the sum of the log10 of every point: where the complexity lives."),
)

VARIATION_POINT_COLUMNS = (
    ("variation_point", "Path of the variation point in the feature tree (Parent > Child)."),
    ("depth", "Depth in the tree (1 = direct child of MTG Card)."),
    ("group_kind", "How its children are combined: mandatory, optional, alternative (exactly one), or (one or more), [a..b] or mixed."),
    ("concrete_features", "Concrete (non-abstract) features under the point."),
    ("model_space", "Exact configurations of the point in the global model on its own (integer), with the constraints internal to it."),
    ("model_space_sci", "Same number as a x 10^b."),
    ("model_space_log10", "log10 of model_space."),
    ("model_space_z3", "Configurations of the point listed one by one with the flamapy Z3 plugin (only when small enough to enumerate)."),
    ("z3_matches", "True when the Z3 plugin count equals model_space: independent verification of the counter."),
    ("observed_distinct_configurations", "Different configurations of this point seen in all cards (the card projected on the point)."),
    ("observed_pct_of_model_space", "Observed distinct configurations of the point as a percentage of its model space (a x 10^b %)."),
    ("cards_using_point", "Cards that select the point (e.g. cards that have triggered abilities)."),
    ("cards_using_point_pct", "Percentage of all cards that select the point."),
    ("mean_features_when_used", "Average number of selected features inside the point, for the cards that use it."),
)

CARDINALITY_MAXIMA_COLUMNS = (
    ("variation_point", "Path of the group [a..b] or counter in the global model. The last two rows are the limits on the whole card."),
    ("counts", "What is counted in a card: different variants of the group (two abilities that deal damage are one variant) or abilities."),
    ("model_maximum", "Upper bound in the global model."),
    ("cards_maximum", "Largest value found in a card (must equal model_maximum)."),
    ("cards_at_maximum", "Different cards (by name) with that value."),
    ("example_cards", "Up to five of those cards, with the first set where they appear."),
    ("variants_of_first_example", "Variants that the first of those cards has."),
)

POINT_EVOLUTION_COLUMNS = (
    ("expansion_order", "Position of the expansion in Phase 1 order."),
    ("expansion_code", "Official set code."),
    ("release_year", "Release year."),
    ("variation_point", "Path of the variation point."),
    ("cards_using_point", "Cards of the expansion that select the point."),
    ("observed_distinct_in_expansion", "Distinct configurations of the point among the cards of the expansion."),
    ("cumulative_observed_distinct", "Distinct configurations of the point observed in expansions 1..k."),
    ("model_space_log10", "log10 of the point's space in the model of this expansion (empty if the point does not exist there)."),
)

FIRST_SEEN_COLUMNS = (
    ("feature", "Feature name."),
    ("first_expansion_order", "Phase 1 position of the first expansion whose cards use the feature."),
    ("first_expansion_code", "Code of that expansion."),
    ("first_release_date", "Its release date."),
    ("first_release_year", "Its release year."),
)

CONFIGURATION_FREQUENCY_COLUMNS = (
    ("cards_sharing_configuration", "Number of different cards (by name) with exactly the same configuration, in ranges."),
    ("configurations", "Observed configurations realized by that many cards."),
    ("card_names", "Card names in those configurations."),
)

CONFIGURATION_SIZE_COLUMNS = (
    ("features_selected", "Number of concrete features that a configuration selects."),
    ("distinct_configurations", "Observed configurations of that size."),
)

FEATURE_USAGE_COLUMNS = (
    ("feature", "Concrete feature of the global model."),
    ("variation_point", "Top-level variation point it belongs to."),
    ("cards_using_feature", "Different cards (by name) that select the feature."),
    ("cards_using_feature_pct", "Percentage of all different cards that select it."),
)

VARIANT_COLUMNS = (
    ("variation_point", "Path of the group of variants in the global model, at any depth."),
    ("variant", "Feature that can be chosen in that group."),
    ("rank", "Position among the variants of the point, by number of cards (1 = the most used)."),
    ("cards", "Different cards (by name) that have the variant."),
    ("cards_pct", "Percentage of all the different cards that have it."),
    ("cards_pct_of_point", "Percentage of the cards that use the variation point that have it. A card can have several variants, so a point can add up to more than 100%."),
    ("model_configurations", "Exact number of configurations of the model that have the variant, with every constraint."),
    ("model_configurations_sci", "The same number as a x 10^b."),
    ("model_pct", "Percentage of all the configurations of the model that have it."),
    ("model_pct_of_point", "Percentage of the configurations that use the variation point that have it."),
    ("cards_to_model_ratio", "cards_pct_of_point / model_pct_of_point: above 1, the variant is more common in the cards than it would be if every configuration of the model were equally likely."),
)

# The exact integer is only written for the global model; here a x 10^b is enough.
VARIANT_BY_EXPANSION_COLUMNS = (
    ("expansion_order", "Position of the expansion."),
    ("expansion_code", "Set code. The cards and the model are those of this set."),
) + tuple(c for c in VARIANT_COLUMNS if c[0] != "model_configurations")

FEATURES_BY_POINT_COLUMNS = (
    ("variation_point", "Top-level variation point of the global model."),
    ("features", "Features in its subtree, itself included."),
    ("boolean_features", "Of those, concrete Boolean features (variants)."),
    ("integer_features", "Of those, Integer features (numbers with bounds)."),
    ("abstract_features", "Of those, abstract features (structure only)."),
)

ANALYZABILITY_COLUMNS = (
    ("expansion_order", "Position of the expansion in Phase 1 order (empty for the global model)."),
    ("expansion_code", "Set code, or ALL_EXPANSIONS for the global model."),
    ("model_features", "Features of the model."),
    ("model_constraints", "Cross-tree constraints of the model."),
    ("read_seconds", "Reading and parsing the UVL file with Flamapy."),
    ("count_seconds", "Counting the configurations exactly, with every constraint, with our counter."),
    ("translate_seconds", "Translating the feature model to Z3."),
    ("satisfiable_seconds", "Deciding whether the model has at least one configuration (Z3)."),
    ("card_seconds", "Checking whether one card is a valid configuration (Z3, average over a few cards)."),
    ("core_dead_seconds", "Computing the core and dead features (Z3 backbone)."),
    ("false_optional_seconds", "Computing the false-optional features (Z3)."),
    ("satisfiable", "True if the model has at least one configuration."),
    ("core_features", "Features present in every configuration."),
    ("dead_features", "Features present in no configuration (should be 0)."),
    ("false_optional_features", "Features declared optional that are in fact mandatory."),
)

ENUMERATION_COLUMNS = (
    ("variation_point", "Variation point of the global model."),
    ("configurations", "Configurations enumerated by the Z3 plugin."),
    ("seconds", "Time to enumerate them."),
)

FILES = {
    "expansions.csv": EXPANSION_COLUMNS,
    "top_level_space.csv": TOP_LEVEL_COLUMNS,
    "variation_points.csv": VARIATION_POINT_COLUMNS,
    "cardinality_maxima.csv": CARDINALITY_MAXIMA_COLUMNS,
    "variation_point_evolution.csv": POINT_EVOLUTION_COLUMNS,
    "feature_first_seen.csv": FIRST_SEEN_COLUMNS,
    "configuration_frequency.csv": CONFIGURATION_FREQUENCY_COLUMNS,
    "configuration_size.csv": CONFIGURATION_SIZE_COLUMNS,
    "feature_usage.csv": FEATURE_USAGE_COLUMNS,
    "variant_distribution.csv": VARIANT_COLUMNS,
    "variant_distribution_by_expansion.csv": VARIANT_BY_EXPANSION_COLUMNS,
    "features_by_point.csv": FEATURES_BY_POINT_COLUMNS,
    "analyzability.csv": ANALYZABILITY_COLUMNS,
    "enumeration.csv": ENUMERATION_COLUMNS,
}

# ---------------------------------------------------------------- charts
# Which research question each chart answers is in ``research_questions.py``.
CHARTS: dict[str, tuple[str, str]] = {
    # RQ1
    "top_level_space": (
        "Modeled space of each characteristic",
        "Configurations that the global model allows for each top-level variation point, as a power of ten. Each one is "
        "counted on its own; the space of the whole model is roughly their product, so the longest bars are the main drivers "
        "of complexity.",
    ),
    "nested_point_space": (
        "Modeled space inside the characteristics",
        "The same measure one level below: the parts of the type line, the rules text, and so on. It shows which part of "
        "each characteristic makes it large.",
    ),
    "features_by_point": (
        "Features of each characteristic",
        "Features of the global model under each top-level variation point: concrete Boolean features (variants), Integer "
        "features (bounded numbers) and abstract features (structure only). Many features do not imply many "
        "configurations: subtypes are numerous, but a card has few of them.",
    ),
    "model_size_vs_space": (
        "Size and modeled space of each expansion",
        "One point per expansion: the features of its own model and the configurations that this model allows, as a power "
        "of ten.",
    ),
    # RQ2
    "point_space": (
        "Modeled and realized configurations of each variation point",
        "For each variation point of the global model, configurations allowed by the model and different configurations "
        "found in the published cards, as powers of ten. Bars of similar length mark points that the cards fill almost "
        "completely; a large difference marks the points with most unrealized combinations.",
    ),
    "configuration_frequency": (
        "Cards that share a configuration",
        "Realized configurations by the number of different cards that have them. Cards with the same configuration are "
        "those that the model cannot tell apart. Reprints of a card count once.",
    ),
    "configuration_size": (
        "Size of the realized configurations",
        "Realized configurations by the number of concrete features they select. It shows in which region of the space, "
        "from simple to complex cards, the published cards are.",
    ),
    "feature_usage": (
        "How many cards use each feature",
        "Concrete features of the global model by the percentage of different cards that select them. Features on the left "
        "are almost never used.",
    ),
    "variant_distribution": (
        "Variants of each variation point: cards and models",
        "Variants of a variation point from the most to the least used in published cards. Each bar is a percentage of the "
        "cards, or of the configurations of a model, that use that variation point. Something can have several variants at "
        "once, so the bars can add up to more than 100%. The share of a model does not say how common a variant is, but where "
        "its configurations concentrate: a variant weighs more the more choices it opens. For example, a creature also "
        "chooses its subtypes, power and toughness, each value being a different configuration. Almost all the "
        "configurations of a model are therefore creatures, although many of the cards are not.",
    ),
    "duplicates": (
        "Repeated configurations within an expansion",
        "Percentage of the cards of each expansion that repeat the configuration of another card of the same expansion "
        "(basic lands, creatures without abilities...).",
    ),
    # RQ3
    "space_vs_observed": (
        "Modeled and realized configurations over time",
        "Configurations allowed by the model built from all the expansions up to each date, and different configurations "
        "found in the cards published up to that date, as powers of ten. The distance between the lines is the part of "
        "the space without cards.",
    ),
    "coverage": (
        "Realized share of the modeled space over time",
        "Realized configurations as a percentage of the modeled ones, both accumulated up to each date, as a power of ten. "
        "A falling line means that the model grows faster than the set of cards.",
    ),
    "model_growth": (
        "Features of the cumulative model",
        "Features of the model built from all the expansions up to each date. It grows when new subtypes, keywords, or "
        "ability patterns appear.",
    ),
    "cumulative_configurations": (
        "Different cards and configurations over time",
        "Different cards and different configurations accumulated up to each date. If the line of configurations separates "
        "from the line of cards, new cards repeat known configurations.",
    ),
    "new_configurations": (
        "Novelty of each expansion",
        "Percentage of the configurations of each expansion that no earlier expansion had. Expansions made of reprints "
        "have low values.",
    ),
    "card_complexity": (
        "Structural complexity of a card",
        "Features that a card selects in each expansion (mean and 90th percentile) and mean number of abilities.",
    ),
    "point_evolution": (
        "Realized configurations of a variation point over time",
        "Different configurations of a variation point found in the cards up to each date.",
    ),
    # RQ4
    "analysis_times": (
        "Time of each automated analysis",
        "Time of each analysis with Flamapy and Z3: in the median set model, in the slowest one, and in the global model. "
        "The axis is logarithmic. Counting uses our exact counter, not Z3.",
    ),
    "analysis_scaling": (
        "Analysis time and model size",
        "One point per model, the global model being the largest. The time axis is logarithmic.",
    ),
    "enumeration_scaling": (
        "Time to enumerate configurations",
        "One point per variation point small enough to list all its configurations with Z3. Both axes are logarithmic. The "
        "time grows with the number of configurations, so the complete space cannot be enumerated.",
    ),
    # RQ5
    "scope_space": (
        "Modeled space of each characteristic in both studies",
        "Configurations of each top-level variation point, as a power of ten, in the global model of the core and "
        "expansion sets and in that of the complete catalog.",
    ),
    "scope_growth": (
        "Growth of the modeled space in both studies",
        "Configurations allowed by the cumulative model up to each date, as a power of ten, with core and expansion sets "
        "only and with the complete catalog."
        " Some promotional sets collect cards of many years under a single date, which causes sudden jumps (Magic Online "
        "Promos, 2002).",
    ),
    "set_type_complexity": (
        "Complexity of the cards by type of set",
        "Mean number of features per card in each type of set of the complete catalog, for types with three or more sets. "
        "The types of the main study are highlighted.",
    ),
}
