# Shenandoah AllTrails pilot results

The analysis used 35 Shenandoah AllTrails exports. All 35 contained readable
route geometry. One downloaded route, Sugarloaf Mountain Loop in Maryland,
was excluded before the analysis. Seventeen Shenandoah routes were matched
to equivalent NPS published hikes for the distance and elevation-gain
comparison. Thirteen other Shenandoah routes represented different or
incomplete traversals, and five were held out because a match could not be
verified.

## Route alignment

Each result is the median of the 35 per-hike percentages. Each sampled
point was assigned its horizontal distance to the nearest mapped trail
segment. Routes were sampled at equal intervals no greater than 10 m
along each exported geometry, in a local WGS 84 east–north projection.

| Distance from reference line | NPS park inventory only | NPS park inventory plus Appalachian Trail centerline |
| --- | ---: | ---: |
| Within 10 m | 78.8% | 97.0% |
| Within 25 m | 89.0% | 99.1% |
| Within 50 m | 91.5% | 100.0% |

At 25 m, the across-hike range was 0.0–100.0% with the park inventory and
0.3–100.0% with the Appalachian Trail centerline added. The median of the
per-hike median offsets went from 2.18 m to 1.37 m. Hightop Peak is an
example of dependence on reference coverage. Its share within 25 m went
from 0.0% to 100.0% once the Appalachian Trail centerline was included.
The route geometry was the same in both calculations.

## Published measurements for the 17 reviewed route pairs

Signed differences are AllTrails minus NPS. Distances and gains are the
values published by each source for the matched hikes. A zero difference
means the displayed values are equal at their published precision.

| Outcome | Median absolute difference | Median signed difference | Range of signed differences | AllTrails higher / equal / lower |
| --- | ---: | ---: | ---: | ---: |
| Distance | 0.10 mi | 0.00 mi | −0.30 to +0.40 mi | 7 / 6 / 4 |
| Elevation gain | 57 ft | −48 ft | −213 to +234 ft | 2 / 0 / 15 |

Routes were reviewed against the NPS hike directions, visible trailhead
and turnaround or loop geometry, mapped segment names, and export
waypoints where available. Eligibility was based on route identity and the
availability of both published values. The distance and gain differences
in the table were calculated only for retained pairs. Small variations
within parking areas, approaches, and viewpoints may remain.

## Draft Results paragraph

Of the 36 AllTrails route exports, 35 were retained for the spatial
comparison in Shenandoah National Park. The median hike had 89.0% of its
sample points within 25 m of an NPS park-inventory trail line. This
increased to 99.1% when the Appalachian Trail centerline was added to the
reference network. Among the 17 hikes with comparable published routes,
the median absolute distance difference was 0.10 mi and the median
absolute elevation-gain difference was 57 ft. AllTrails reported lower
elevation gain than NPS for 15 of the 17 matched hikes, and the median
signed elevation-gain difference was −48 ft.

## Interpretation and analysis files

Nearest-line proximity describes agreement with the mapped network.
A route may closely follow park trails and still use a different start,
connector or turnaround. For example, the Cedar Run and Whiteoak Canyon
export achieved 100% within 25 m, but its trailhead differed from the
published NPS route, so the published figures were left out of the
paired analysis. The reported measurement differences can also reflect
rounding and different measurement conventions. The convenience sample
and shared segments among some hikes limit generalization. The original CSV mislabeled the displayed Activities-tab counts as review
counts. The corrected snapshot supplies these as `activities_count`,
and [the hypothesis results](shenandoah-hypothesis-results.md) use them
as a route-level proxy for recorded activity. The number of recordings
used to create each published route was unknown.

- `reference-output/comparison/per-hike-results.csv` contains the 35 analyzed routes, original export
  filenames, both spatial comparisons, and differences for reviewed pairs.
- `route-review-and-exclusions.csv` documents all 36 pairing decisions,
  including the Maryland exclusion and the NPS source for each comparison.
  The route_file column identifies the standardized copy used in the run.
- `nearest-nps-segments.csv` and `nearest-nps-and-at-segments.csv` list
  mapped segments identified as the nearest trail for samples within 50 m.
- `data/appalachian-centerline.geojson` is the line data returned by
  the supplemental spatial query for the Shenandoah vicinity.
- `reference-output/figures/figure-1-route-alignment.png` shows how the reference layer and
  distance threshold affected measured alignment.

### Reference sources

- [NPS Public Trails Geographic, layer 0](https://mapservices.nps.gov/arcgis/rest/services/NationalDatasets/NPS_Public_Trails_Geographic/FeatureServer/0)
  — primary reference, Shenandoah park code SHEN, snapshot 2026-12-02 UTC.
- [Appalachian National Scenic Trail centerline, layer 3](https://services.arcgis.com/HRPe58bUyBqyyiCt/ArcGIS/rest/services/at_centerline/FeatureServer/3)
  — the NPS Appalachian Trail Park Office and Appalachian Trail Conservancy,
  queried 2026-12-07 UTC. Used only for supplemental geometry calculations
  and identifying Appalachian Trail sections during route review.
- [Shenandoah National Park hike index](https://www.nps.gov/shen/planyourvisit/trails-location.htm)
  — individual published hike pages are linked in the review CSV.
