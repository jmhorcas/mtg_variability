## Model space vs observed space (cumulative)

`space_vs_observed`

Blue: size of the configuration space of the feature model built from the union of all expansions up to each year (exact integer, drawn as its power of ten because it has hundreds of digits). Orange: number of different configurations actually found in the printed cards up to that year. The huge distance is the slack of the abstraction: the model allows many combinations of abilities that no card has. The orange curve growing slowly shows that new sets add few genuinely new configurations.

## Share of the model space that is observed (cumulative)

`coverage`

Observed distinct configurations divided by the model space, as a power of ten of the percentage. It is far below 1 % at every point: printed cards occupy an extremely small part of what the model allows. A line going down means the model grows faster than the cards do.

## Features of the cumulative model

`model_growth`

Number of features of the model built from the expansions up to each year. It grows when new subtypes, keywords, ability patterns or numeric ranges appear (new mechanics).

## New configurations per expansion

`new_configurations`

For each expansion, how many of its configurations had never been seen in earlier expansions. Peaks mark expansions that introduced many new mechanics or card shapes; the trend shows whether design keeps producing novelty.

## Cumulative distinct configurations

`cumulative_configurations`

Running total of different configurations observed. A flattening curve means later sets mostly reuse existing configurations.

## Cards the model cannot tell apart

`duplicates`

Percentage of cards of each expansion that repeat the configuration of another card in the same expansion (basic lands, vanilla creatures, reprinted shapes). High values are typical of small or land-heavy sets.

## Complexity of a card

`card_complexity`

Average and 90th percentile of the number of features a card selects, and the average number of abilities. Rising lines mean cards are becoming more complex over time.

## Size of each expansion's model

`model_per_expansion`

Features and cross-tree constraints of the model of each expansion on its own. It depends strongly on the number of cards of the expansion (promotional sets are small).

## Where the configuration space lives

`top_level_space`

log10 of the configurations contributed by each top-level variation point of the model. Adding the exponents gives the exponent of the total space: the largest bar is the point that makes the game most variable (rules text).

## Variation points: model space vs observed

`point_space`

For each variation point of the global model: log10 of the configurations the model allows (blue) and the distinct configurations seen in all printed cards (orange). Points where both are close are well 'filled' by real cards; points with a large gap are where the abstraction is most permissive.

## Evolution of a variation point

`point_evolution`

Cumulative distinct configurations of the selected variation point observed up to each year, and the cards of each expansion that use it.