# RQ1. Complexity

How large and structurally complex is the modeled variability space of MTG cards, and which variation points primarily drive this complexity?

**In brief**

- The global model has 1,174 features (198 of them numeric) and 260 constraints, and admits exactly 5.35 x 10^66 configurations.
- Text Rules is the main driver, with 53% of the exponents of all the points, followed by Type Line (23%) and Mana Cost (11%).
- The constraints between features matter: without them the space would be 4.65 x 10^127, 10^61 times larger.
- Within the rules text, Activated Abilities (10^22) and Triggered Abilities (10^21) contribute the most.

## Modeled space of each characteristic

`rq1_top_level_space`

Configurations that the global model allows for each top-level variation point, as a power of ten. Each one is counted on its own; the space of the whole model is roughly their product, so the longest bars are the main drivers of complexity.

## Modeled space inside the characteristics

`rq1_nested_point_space`

The same measure one level below: the parts of the type line, the rules text, and so on. It shows which part of each characteristic makes it large.

## Features of each characteristic

`rq1_features_by_point`

Features of the global model under each top-level variation point: concrete Boolean features (variants), Integer features (bounded numbers) and abstract features (structure only). Many features do not imply many configurations: subtypes are numerous, but a card has few of them.

## Size and modeled space of each expansion

`rq1_model_size_vs_space`

One point per expansion: the features of its own model and the configurations that this model allows, as a power of ten.

# RQ2. Realization

What proportion of the modeled configuration space is realized by published cards, and how are realized configurations distributed across the modeled variability space?

**In brief**

- The 26,831 different cards realize 25,476 configurations: 4.76 x 10^-61 % of the modeled space.
- 97% of the realized configurations belong to a single card.
- Use is very uneven: 55% of the features appear in fewer than 1 in 1,000 cards.
- The simplest points are fully realized (Layout, Colors, Color Identity, Loyalty).
- Cards concentrate on a few variants: 30 of the 173 keyword abilities add up to 80% of their uses. Flying, the most common, is in 25% of the cards with keywords, but in 0.39% of the configurations with keywords.
- In the model, the variants that carry numbers weigh the most, because each value is a different configuration: Suspend is in 21% of the configurations with keywords and in 0.47% of the cards with keywords.

## Modeled and realized configurations of each variation point

`rq2_point_space`

For each variation point of the global model, configurations allowed by the model and different configurations found in the published cards, as powers of ten. Bars of similar length mark points that the cards fill almost completely; a large difference marks the points with most unrealized combinations.

## Cards that share a configuration

`rq2_configuration_frequency`

Realized configurations by the number of different cards that have them. Cards with the same configuration are those that the model cannot tell apart. Reprints of a card count once.

## Size of the realized configurations

`rq2_configuration_size`

Realized configurations by the number of concrete features they select. It shows in which region of the space, from simple to complex cards, the published cards are.

## How many cards use each feature

`rq2_feature_usage`

Concrete features of the global model by the percentage of different cards that select them. Features on the left are almost never used.

## Variants of each variation point: cards and models

`rq2_variant_distribution`

Variants of a variation point from the most to the least used in published cards. Each bar is a percentage of the cards, or of the configurations of a model, that use that variation point. Something can have several variants at once, so the bars can add up to more than 100%. In the models, variants that carry numbers weigh more, because each value is a different configuration.

## Repeated configurations within an expansion

`rq2_duplicates`

Percentage of the cards of each expansion that repeat the configuration of another card of the same expansion (basic lands, creatures without abilities...).

# RQ3. Evolution

How do the modeled variability space, realized configurations, and per-card structural complexity evolve across expansions?

**In brief**

- From 1993 to 2026, the cumulative model grows from 10^23 to 10^67 configurations, and the realized ones from 276 to 25,476.
- A card selects 24.6 features on average in the first five years and 28.6 in the last five (+16%).
- In those periods, 48% and 83% of the configurations of an expansion had not appeared before.

## Modeled and realized configurations over time

`rq3_space_vs_observed`

Configurations allowed by the model built from all the expansions up to each date, and different configurations found in the cards published up to that date, as powers of ten. The distance between the lines is the part of the space without cards.

## Realized share of the modeled space over time

`rq3_coverage`

Realized configurations as a percentage of the modeled ones, both accumulated up to each date, as a power of ten. A falling line means that the model grows faster than the set of cards.

## Features of the cumulative model

`rq3_model_growth`

Features of the model built from all the expansions up to each date. It grows when new subtypes, keywords, or ability patterns appear.

## Different cards and configurations over time

`rq3_cumulative_configurations`

Different cards and different configurations accumulated up to each date. If the line of configurations separates from the line of cards, new cards repeat known configurations.

## Novelty of each expansion

`rq3_new_configurations`

Percentage of the configurations of each expansion that no earlier expansion had. Expansions made of reprints have low values.

## Structural complexity of a card

`rq3_card_complexity`

Features that a card selects in each expansion (mean and 90th percentile) and mean number of abilities.

## Realized configurations of a variation point over time

`rq3_point_evolution`

Different configurations of a variation point found in the cards up to each date.

# RQ4. Analyzability

To what extent can state-of-the-art automated analysis handle the resulting variability models, and what scalability limitations arise?

**In brief**

- Z3 decides the satisfiability of each of the 144 set models in at most 0.1 s, and of the global model in 0.5 s. No model has dead features.
- Analyses that ask about every feature scale worse: core and dead features take 0.9 s in the median set and 107.1 s in the global model.
- Enumeration is the main limitation: Z3 lists about 189 configurations per second, so it only counts small variation points (16 of 35 here).
- Our counter obtains the exact size of the whole space, with every constraint and without listing it, in 1 ms for the global model.

## Time of each automated analysis

`rq4_analysis_times`

Time of each analysis with Flamapy and Z3: in the median set model, in the slowest one, and in the global model. The axis is logarithmic. Counting uses our exact counter, not Z3.

## Analysis time and model size

`rq4_analysis_scaling`

One point per model, the global model being the largest. The time axis is logarithmic.

## Time to enumerate configurations

`rq4_enumeration_scaling`

One point per variation point small enough to list all its configurations with Z3. Both axes are logarithmic. The time grows with the number of configurations, so the complete space cannot be enumerated.

# RQ5. Generality

To what extent do the findings for core and expansion sets hold when the analysis is extended to the complete catalog of MTG sets, including supplemental products?

**In brief**

- Going from 144 to 740 sets adds 8,705 different cards and 222 features, and the modeled space grows from 10^67 to 10^72.
- Rules text provides 53% of the exponent in the main study and 49% in the complete catalog.
- The realized share goes from 4.76 x 10^-61 % to 1.07 x 10^-66 %.
- A card selects 28.4 features on average in the main sets and 28.1 in the complete catalog, with every card encoded in the same model.

## Modeled space of each characteristic in both studies

`rq5_scope_space`

Configurations of each top-level variation point, as a power of ten, in the global model of the core and expansion sets and in that of the complete catalog.

## Growth of the modeled space in both studies

`rq5_scope_growth`

Configurations allowed by the cumulative model up to each date, as a power of ten, with core and expansion sets only and with the complete catalog. Some promotional sets collect cards of many years under a single date, which causes sudden jumps (Magic Online Promos, 2002).

## Complexity of the cards by type of set

`rq5_set_type_complexity`

Mean number of features per card in each type of set of the complete catalog, for types with three or more sets. The types of the main study are highlighted.
