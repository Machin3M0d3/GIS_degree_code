# Shenandoah Analysis
This code compares the exported geojson from AllTrails archive against the National Park Serivice. The report distinguishes the route alignments from the published measurement pairs.

The park reference contains the NPS public trail lines for park code SHEN.
The supplemental geometry is the NPS–Appalachian Trail Conservancy centerline for the Shenandoah vicinity.

The data files carry the source URLs and retrieval timestamps.
The comparison samples points at intervals no greater than 10 m and calculates horizontal distance to the nearest mapped trail segment.

Percentages are calculated per hike before taking the median across hikes.
The 10, 25, and 50 m thresholds are analysis choices. A section can be near a mapped trail even when it is part of a different hike.

Secondary, figures will be created from the run of data added. The plotting script writes a PNG at 300 dpi and a vector SVG for each figure,
along with a caption file with the actual sample sizes.

## Create environment
'''powershell
python -m venv .venv
.venv\Scripts\Activate
python -m pip install -r requirements.txt
'''

## Run the Analysis
### Data needed to run code:
1. The geojson from AllTrails into GeoJsonHikes folder
2. The excel file that accompanies under data as "alltrails_entry.csv"

'''powershell
py -3.14 .\run_shenandoah.py --alltrails ".\data\alltrails_entry.csv" --output ".\results"
py -3.14 .\analyze_activity.py --results ".\results\per-hike-results.csv" --activities ".\data\alltrails_entry.csv" --output ".\activity-results"
'''

### The Results:
- `summary.md` with the geometry results, the paired distance and gain
  statistics, and information about any exports skipped or missing.
- `per-hike-results.csv` with both reference-network comparisons, the original
  filenames, and published differences where the match was approved.
- `route-review-and-exclusions.csv` with the route-level match decisions,
  source URLs, and reasons for exclusions or holds.
- Two nearest-segment CSVs for the park inventory and the augmented network.

## Make Visual Frigures:

'''powershell
py -3.14 .\plot_shenandoah.py --results ".\results\per-hike-results.csv" --output ".\figures"
py -3.14 .\analyze_activity.py --results ".\results\per-hike-results.csv" --activities ".\data\alltrails_entry.csv" --output ".\activity-figures" --figure   
'''

### Figure 1. AllTrails Route Alignment by Reference Network
Each bar is the median of the per-hike percentages.

For each hike, the analysis sampled the exported line at intervals no greater than 10 m along the route and measured the horizontal distance from each sample point to the nearest reference trail line.

The percentages were calculated per hike before taking the median, so each hike contributes equally.

The two sets of bars use the same AllTrails routes
with different reference networks.

### Figure 2. Differences in Published Trail Distance and Elevation Gain
Each row is a reviewed hike match. Panel A shows the published distance difference in miles.

Panel B shows the published elevation-gain difference in feet. Both panels subtract NPS from AllTrails. Points to the left of the dashed zero line indicate lower AllTrails values.

This figure compares published values for matching route variants. Rounding and
measurement conventions can contribute to the differences. The analysis did
not test the effect of GPS contribution volume.

### Figure 3. 
Activity counts are shown on a logarithmic scale.
The left panel shows absolute distance differences in miles,
and the right panel shows absolute elevation-gain differences in feet.

## Check the outputs

| File | Contents |
| --- | --- |
| `results/summary.md` | Route-alignment results, published differences and the input CSV fingerprint |
| `results/per-hike-results.csv` | Per-hike geometry metrics and approved AllTrails–NPS measurement differences |
| `activity-results/activity-summary.md` | Spearman correlations, one-sided permutation p-values and Holm-adjusted p-values |
| `activity-results/activity-hike-pairs.csv` | The matched activity counts and absolute differences used in the tests |
| `activity-results/activity-tests.csv` | Exact test statistics and p-values |