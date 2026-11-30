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
    # observed
    ("cards_in_expansion", "Number of printed cards (rows) of the expansion, reprints included."),
    ("distinct_card_names", "Number of different card names in the expansion."),
    ("new_card_names", "Card names that had not appeared in any earlier expansion."),
    ("distinct_configurations_observed", "Number of different configurations of the feature model among the cards of the expansion. Cards that the model cannot tell apart (e.g. every basic Plains) share one configuration and count once."),
    ("new_configurations", "Configurations of this expansion that no earlier expansion had (novelty)."),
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
    ("cumulative_model_features", "Distinct features in the models of expansions 1..k."),
    ("model_space", "Exact number of configurations of the feature model of this expansion (integer), counting tree structure and numeric domains. Upper bound: cross-tree constraints are not applied."),
    ("model_space_sci", "Same number written as a x 10^b."),
    ("model_space_log10", "log10 of model_space (exponent b): useful to plot numbers with hundreds of digits."),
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
    ("model_space", "Exact number of configurations of that subtree (integer)."),
    ("model_space_log10", "log10 of model_space."),
    ("share_of_total_log10", "Fraction of the model's total log10 space contributed by this point: where the complexity lives."),
)

VARIATION_POINT_COLUMNS = (
    ("variation_point", "Path of the variation point in the feature tree (Parent > Child)."),
    ("depth", "Depth in the tree (1 = direct child of MTG Card)."),
    ("group_kind", "How its children are combined: mandatory, optional, alternative (exactly one), or (one or more), [a..b] or mixed."),
    ("concrete_features", "Concrete (non-abstract) features under the point."),
    ("model_space", "Exact configurations of the point in the global model (integer, tree structure + numeric domains)."),
    ("model_space_sci", "Same number as a x 10^b."),
    ("model_space_log10", "log10 of model_space."),
    ("model_space_with_constraints_z3", "Configurations counted by the flamapy Z3 plugin including the constraints internal to the point (only when small enough to enumerate)."),
    ("z3_matches_structural", "True when the Z3 plugin count equals model_space: independent verification of the counter."),
    ("observed_distinct_configurations", "Different configurations of this point seen in all cards (the card projected on the point)."),
    ("observed_pct_of_model_space", "Observed distinct configurations of the point as a percentage of its model space (a x 10^b %)."),
    ("cards_using_point", "Cards that select the point (e.g. cards that have triggered abilities)."),
    ("cards_using_point_pct", "Percentage of all cards that select the point."),
    ("mean_features_when_used", "Average number of selected features inside the point, for the cards that use it."),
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

FILES = {
    "expansions.csv": EXPANSION_COLUMNS,
    "top_level_space.csv": TOP_LEVEL_COLUMNS,
    "variation_points.csv": VARIATION_POINT_COLUMNS,
    "variation_point_evolution.csv": POINT_EVOLUTION_COLUMNS,
    "feature_first_seen.csv": FIRST_SEEN_COLUMNS,
}

# ---------------------------------------------------------------- charts
CHARTS: dict[str, tuple[str, str]] = {
    "space_vs_observed": (
        "Model space vs observed space (cumulative)",
        "Blue: size of the configuration space of the feature model built from the union of all expansions up to each year "
        "(exact integer, drawn as its power of ten because it has hundreds of digits). Orange: number of different "
        "configurations actually found in the printed cards up to that year. The huge distance is the slack of the "
        "abstraction: the model allows many combinations of abilities that no card has. The orange curve growing "
        "slowly shows that new sets add few genuinely new configurations.",
    ),
    "coverage": (
        "Share of the model space that is observed (cumulative)",
        "Observed distinct configurations divided by the model space, as a power of ten of the percentage. "
        "It is far below 1 % at every point: printed cards occupy an extremely small part of what the model allows. "
        "A line going down means the model grows faster than the cards do.",
    ),
    "model_growth": (
        "Features of the cumulative model",
        "Number of features of the model built from the expansions up to each year. It grows when new subtypes, "
        "keywords, ability patterns or numeric ranges appear (new mechanics).",
    ),
    "new_configurations": (
        "New configurations per expansion",
        "For each expansion, how many of its configurations had never been seen in earlier expansions. "
        "Peaks mark expansions that introduced many new mechanics or card shapes; the trend shows whether "
        "design keeps producing novelty.",
    ),
    "cumulative_configurations": (
        "Cumulative distinct configurations",
        "Running total of different configurations observed. A flattening curve means later sets mostly reuse "
        "existing configurations.",
    ),
    "duplicates": (
        "Cards the model cannot tell apart",
        "Percentage of cards of each expansion that repeat the configuration of another card in the same expansion "
        "(basic lands, vanilla creatures, reprinted shapes). High values are typical of small or land-heavy sets.",
    ),
    "card_complexity": (
        "Complexity of a card",
        "Average and 90th percentile of the number of features a card selects, and the average number of abilities. "
        "Rising lines mean cards are becoming more complex over time.",
    ),
    "model_per_expansion": (
        "Size of each expansion's model",
        "Features and cross-tree constraints of the model of each expansion on its own. It depends strongly on the "
        "number of cards of the expansion (promotional sets are small).",
    ),
    "top_level_space": (
        "Where the configuration space lives",
        "log10 of the configurations contributed by each top-level variation point of the model. "
        "Adding the exponents gives the exponent of the total space: the largest bar is the point that makes the "
        "game most variable (rules text).",
    ),
    "point_space": (
        "Variation points: model space vs observed",
        "For each variation point of the global model: log10 of the configurations the model allows (blue) and the "
        "distinct configurations seen in all printed cards (orange). Points where both are close are well "
        "'filled' by real cards; points with a large gap are where the abstraction is most permissive.",
    ),
    "point_evolution": (
        "Evolution of a variation point",
        "Cumulative distinct configurations of the selected variation point observed up to each year, "
        "and the cards of each expansion that use it.",
    ),
}
