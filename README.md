# Shenandoah Analysis
This project compares AllTrails route exports with National Park Service (NPS) trail linework in Shenandoah National Park. It also compares published distance and elevation gain for reviewed hike pairs and tests three hypotheses involving displayed AllTrails activity counts, terrain slope, and minor route variants.

The primary reference is the NPS public trail inventory for park code SHEN. The supplemental reference adds the NPS and Appalachian Trail Conservancy centerline for the Shenandoah vicinity. The reference layers record their source URLs and retrieval dates.

The alignment analysis samples each route at intervals no greater than 10 m and measures the horizontal distance to the nearest mapped trail segment. It calculates the percentage of sample points within 10, 25, and 50 m for each hike, then reports the median across hikes. A route can be close to a mapped trail even when it follows a different approach or turnaround. The published measurement comparison therefore uses the subset of hikes reviewed for an NPS route match.

## Create environment
```powershell
py -3.14 -m venv .venv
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


## Make Visual Figures:
Run these commands after generating the route comparison. The first plotting command creates two comparison figures as 300 dpi PNGs and vector SVGs, plus a caption file. The second creates the H1 activity-count scatterplot as a 300 dpi PNG.

```powershell
py -3.14 .\plot_shenandoah.py --results ".\runs\paper\comparison\per-hike-results.csv" --output ".\runs\paper\figures"
py -3.14 .\analyze_activity.py --results ".\runs\paper\comparison\per-hike-results.csv" --activities ".\data\alltrails-observed-2026-12-06.csv" --output ".\runs\paper\h1-with-figure" --figure
```

## Find your inputs and outputs

| Path | Contents |
| --- | --- |
| `GeoJsonHikes/` | Original AllTrails route exports. The runner excludes the out-of-area export. |
| `data/alltrails-observed-2026-12-06.csv` | Recorded AllTrails distance, elevation gain, and displayed activity count |
| `data/nps-reviewed-route-pairs.csv` | NPS hike links, published values, reviewed matches, and exclusion reasons |
| `data/nps-shenandoah.geojson` and `data/appalachian-centerline.geojson` | NPS trail inventory and supplemental Appalachian Trail centerline |
| `data/native-usgs/terrain-slope-samples.csv` | Cached USGS 3DEP terrain slope samples used for H2 |
| `data/native-usgs/terrain-source-log.csv` | Terrain data provenance and checksums |
| `h3-variant-review.csv` | Completed H3 route-variant classifications and supporting evidence |


| New run | Contents |
| --- | --- |
| `runs/paper/comparison/` | Per-hike alignment and published differences, nearest trail names, route pairing decisions, and a summary |
| `runs/paper/h1/` | Activity-count test results, matched per-hike data, and a summary |
| `runs/paper/h2-h3/` | Terrain and route-variant test results, per-hike metrics, a summary, and a blank geometry-review template |
| `runs/paper/figures/` | Route alignment and published measurement figures, plus their captions |
| `runs/paper/h1-with-figure/` | H1 activity-count scatterplot and the H1 test tables |