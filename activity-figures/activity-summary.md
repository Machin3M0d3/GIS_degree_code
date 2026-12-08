# AllTrails activity-count hypothesis tests

Approved route pairs available … 17
Approved pairs with an activity count … 17
Activity column selected … `activities_count`
Input results … `per-hike-results.csv` (SHA-256 `683361556fa052f48046b5613d26bec89b4e3121b80e9e930d09a9015ca8fa05`)
Input activity counts … `alltrails_entry.csv` (SHA-256 `86af4bb591b5968dedf3e4bdb071c0ac58142f2c04eb9f625bc5297a035a780b`)

Each test uses one matched hike per row and absolute AllTrails–NPS differences.
The directional alternative predicts that more displayed activities are associated
with smaller differences, so a negative Spearman correlation is in the predicted
direction. The analysis ranks ties using their average rank.
One-sided p-values use 100,000 random permutations (seed 20261208).
Holm adjustment covers the two planned outcomes. The CSV also includes the unadjusted
two-sided p-values. The decision threshold for Holm-adjusted p-values is .05.

| Outcome | Pairs | Spearman ρ | One-sided p | Holm-adjusted p | Decision |
| --- | ---: | ---: | ---: | ---: | --- |
| Distance | 17 | 0.033 | 0.552 | 0.822 | Fail to reject H₀ |
| Elevation gain | 17 | -0.059 | 0.411 | 0.822 | Fail to reject H₀ |

Displayed activity count is a route-level proxy for recorded activity. The analysis
does not identify the number of tracks AllTrails used to create the published route.
Interpret the tests as exploratory. Some hikes share trail segments, which can
violate the exchangeability assumption used for the permutation p-values.
