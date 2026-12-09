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
```powershell
python -m venv .venv
.venv\Scripts\Activate
python -m pip install -r requirements.txt
```

## Run the Analysis
### Data needed to run code:
1. The geojson from AllTrails into GeoJsonHikes folder
2. The excel file that accompanies under data as "alltrails_entry.csv"

```powershell
py -3.14 .\run_shenandoah.py --alltrails ".\data\alltrails-observed-2026-12-06.csv" --output ".\runs\paper\comparison"
py -3.14 .\analyze_activity.py --results ".\runs\paper\comparison\per-hike-results.csv" --activities ".\data\alltrails-observed-2026-12-06.csv" --output ".\runs\paper\h1"
py -3.14 .\analyze_h2_h3.py --results ".\runs\paper\comparison\per-hike-results.csv" --geometry-review ".\h3-variant-review.csv" --output ".\runs\paper\h2-h3"
py -3.14 .\verify_h3_exact.py ".\runs\paper\h2-h3\h2-h3-hike-metrics.csv"
```


## Make Visual Frigures:
```powershell
py -3.14 .\plot_shenandoah.py --results ".\runs\paper\comparison\per-hike-results.csv" --output ".\runs\paper\figures"
py -3.14 .\analyze_activity.py --results ".\runs\paper\comparison\per-hike-results.csv" --activities ".\data\alltrails-observed-2026-12-06.csv" --output ".\runs\paper\h1-with-figure" --figure
```

## Find your inputs and outputs

| Path | Contents |
| --- | --- |
| `GeoJsonHikes/` | Original AllTrails route downloads, including the out-of-area export that the runner excludes |
| `data/alltrails-observed-2026-12-06.csv` | Hand-collected snapshot with published distance, elevation gain, and displayed activity count |
| `data/nps-reviewed-route-pairs.csv` | NPS hike links and published values, approved matches, and exclusion reasons |
| `data/nps-shenandoah.geojson` and `data/appalachian-centerline.geojson` | NPS park trail inventory and supplemental Appalachian Trail centerline |
| `data/native-usgs/` | USGS 3DEP slope samples and source/checksum log for the reviewed hikes |
| `h3-variant-review.csv` | Completed H3 classifications and route-level evidence |
| `reference-output/comparison/` | Per-hike alignment and published differences, nearest trail names, and pairing decisions |
| `reference-output/h1/` | Activity-count test table, joined per-hike data, summary, and plot |
| `reference-output/h2-h3/` | Terrain and route-variant tests, per-hike data, exact H3 result, and blank review template |
| `reference-output/figures/` | Route alignment and published measurement difference figures |
| `paper/` | Paper-ready findings, methods wording, and the route-comparison overview |