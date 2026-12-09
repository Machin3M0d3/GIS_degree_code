# Shenandoah trail comparison hypothesis results

The hypothesis analyses used up to 17 hike-level matches between AllTrails and National Park Service (NPS) published route metrics. Each outcome was the absolute difference between the published values, measured in miles for distance and feet for elevation gain. At a significance threshold of .05, none of the three directional hypotheses received statistical support.

| Hypothesis and predicted direction | Hikes | Spearman ρ | One-sided p | Decision |
| --- | ---: | ---: | ---: | --- |
| H1 distance · More displayed activities, smaller absolute distance differences | 17 | .033 | .822, Holm-adjusted | Fail to reject the null |
| H1 elevation gain · More displayed activities, smaller absolute gain differences | 17 | −.059 | .822, Holm-adjusted | Fail to reject the null |
| H2 · Steeper terrain, larger absolute gain differences | 17 | .113 | .333 | Fail to reject the null |
| H3 · A documented minor route variant, larger absolute distance differences | 9 | .600 | .111, exact | Fail to reject the null |

*Table note.* H1 and H2 used 100,000 permutation draws with seed 20261208. The unadjusted H1 p-values were .552 for distance and .411 for elevation gain. The Holm adjustment covers the two H1 outcomes. H2 and H3 p-values are unadjusted. The exact H3 calculation enumerated all nine possible assignments of the sole variant flag to the nine resolved hikes. The H2/H3 script’s Monte Carlo estimate for H3 rounds to the same value.

## Methods and results wording

**H1.** Displayed AllTrails activity count had a weak association with absolute published distance differences, Spearman ρ = .033, Holm-adjusted one-sided *p* = .822, and with absolute published elevation-gain differences, ρ = −.059, Holm-adjusted one-sided *p* = .822. Both tests used 17 matched hikes. The count came from the AllTrails Activities tab and was used as a proxy for recorded activity. The number of recordings used to produce each published route was unknown.

**H2.** The median local terrain slope along each exported route was calculated using a USGS 3DEP one-third-arc-second elevation grid and 3,036 valid slope samples distributed across 17 hikes. Median slope was weakly and positively associated with the absolute published elevation-gain difference, Spearman ρ = .113, one-sided *p* = .333. This result did not support the predicted association.

**H3.** The AllTrails export for each matched hike was compared with NPS itinerary directions and available trail linework. The review checked parking approaches, connectors, turnarounds, and viewpoint spurs. A hike was coded as having a variant if any of the four features visibly differed from the referenced itinerary. A hike was coded as having no detected variant if all four checks could be resolved without observing a difference. Eight hikes had unresolved checks and were excluded. The one confirmed variant, Compton Peak, revisited the western viewpoint after visiting the eastern viewpoint. The NPS directions list one visit to each viewpoint followed by an Appalachian Trail return. Compton Peak’s absolute published distance difference was 0.4 mi, compared with a median of 0.1 mi among the eight hikes with no detected variant (range 0.0–0.3 mi). The positive association was statistically inconclusive, Spearman ρ = .600, exact one-sided *p* = .111. The difference for this single hike cannot establish a general pattern or isolate the effect of the repeated spur. [NPS Compton Peak route directions](https://www.nps.gov/thingstodo/compton-peak.htm)

## Interpretation and limits

The results describe agreement between published AllTrails and NPS values for the reviewed hikes. The routes form a small observational sample, some share trail segments, and the permutation tests assume that the relevant labels are exchangeable under the null. The H3 map review was conducted after the initial metric analysis. The checklist documents the route evidence for each classification. A map review can miss short differences, and the eight unresolved hikes limit how broadly H3 can be interpreted.

The earlier network-offset comparison can be reported separately as an exploratory alignment check, Spearman ρ = −.298, one-sided *p* = .880, *n* = 17. That statistic summarizes proximity to the mapped trail network and cannot identify parking approaches, connectors, turnarounds, or viewpoint spurs.

## Reproduce the analysis

Follow the commands in the [project README](../README.md). The completed geometry review is supplied at [h3-variant-review.csv](../h3-variant-review.csv).
