#!/usr/bin/env python3
"""Test terrain steepness (H2) and reviewed minor route variants (H3)."""

import argparse
import csv
import math
from collections import defaultdict
from pathlib import Path
from statistics import median

from analyze_activity import read_csv_snapshot, save_csv, spearman_permutation
from shenandoah_trails import normalized_name

SLOPE_FILE = Path(__file__).resolve().parent / "data" / "native-usgs" / "terrain-slope-samples.csv"
CHECKS = ("parking_approach", "connector", "turnaround", "viewpoint_spur")


def key(filename):
    return normalized_name(Path(filename).stem)


def number(raw, label):
    if not raw.strip():
        return None
    value = float(raw)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"Invalid {label}: {raw!r}")
    return value


def route_slopes(slope_path):
    samples, fingerprint = read_csv_snapshot(slope_path, ("route_file", "along_m", "slope_degrees"))
    grouped = defaultdict(list)
    seen = set()
    for row in samples:
        name = key(row["route_file"])
        position = number(row["along_m"], "along-route sample position")
        if position is None or (name, position) in seen:
            raise ValueError(f"Missing or duplicate sample station for {row['route_file']}")
        seen.add((name, position))
        slope = number(row["slope_degrees"], "slope in degrees")
        if slope is not None and slope > 90:
            raise ValueError(f"Slope must be between 0 and 90 degrees for {row['route_file']}")
        grouped[name].append(slope)

    results = {}
    for name, values in grouped.items():
        usable = [item for item in values if item is not None]
        # With less than 95% coverage, a gap could bias the per-hike median.
        slope = median(usable) if len(usable) >= .95 * len(values) else None
        results[name] = (slope, len(usable), len(values))
    return results, fingerprint


def reviewed_variants(path):
    if path is None:
        return {}, None
    rows, fingerprint = read_csv_snapshot(path, ("route_file", *CHECKS, "evidence"))
    review = {}
    for row in rows:
        name = key(row["route_file"])
        if name in review:
            raise ValueError(f"Duplicate route in H3 review: {row['route_file']}")
        codes = [row[column].casefold().strip() or "unclear" for column in CHECKS]
        if any(code not in {"present", "absent", "unclear"} for code in codes):
            raise ValueError(f"{row['route_file']}: use present, absent, or unclear")
        flag = 1 if "present" in codes else 0 if all(code == "absent" for code in codes) else None
        if flag is not None and not row["evidence"].strip():
            raise ValueError(f"{row['route_file']}: record evidence for a resolved H3 review")
        review[name] = flag
    return review, fingerprint


def make_rows(results, slopes, variants):
    data, review_sheet = [], []
    for row in sorted(results, key=lambda item: item["route_file"]):
        if row["nps_route_match"] != "approved" or row["geometry_status"] != "ok":
            continue
        name = key(row["route_file"])
        slope, usable, expected = slopes.get(name, (None, 0, 0))
        data.append({
            "route_file": row["route_file"], "route_name": row["route_name"],
            "median_terrain_slope_degrees": slope,
            "valid_slope_samples": usable, "total_slope_samples": expected,
            "minor_variant_flag": variants.get(name),
            "augmented_network_p95_offset_m": number(row["with_at_p95_to_nps_m"], "offset"),
            "absolute_distance_difference_mi": number(row["distance_absolute_difference_mi"], "distance difference"),
            "absolute_gain_difference_ft": number(row["gain_absolute_difference_ft"], "gain difference"),
        })
        review_sheet.append({
            **{column: row[column] for column in ("route_file", "route_name", "alltrails_url",
                                                 "nps_hike_url", "match_notes")},
            **dict.fromkeys(CHECKS, "unclear"), "evidence": "",
        })
    if not data:
        raise ValueError("No approved hikes with usable geometry")
    return data, review_sheet


def tests(rows, permutations, seed):
    specs = (
        ("H2: median USGS terrain slope", "median_terrain_slope_degrees", "absolute_gain_difference_ft"),
        ("H3: reviewed minor variant", "minor_variant_flag", "absolute_distance_difference_mi"),
        ("Exploratory: mapped-network offset", "augmented_network_p95_offset_m", "absolute_distance_difference_mi"),
    )
    results = []
    for name, x, y in specs:
        pairs = [(-row[x], row[y]) for row in rows if row[x] is not None and row[y] is not None]
        # Reverse the predictor so the existing lower-tail test evaluates a positive association.
        rho, p, _ = spearman_permutation(pairs, permutations, seed)
        results.append({"test": name, "n": len(pairs), "spearman_rho": None if rho is None else -rho,
                        "p_one_sided_positive": p,
                        "decision": "Insufficient coded pairs or variation" if p is None else
                        "Positive association detected" if p < .05 else "Fail to reject H₀"})
    return results


def show(value):
    return "—" if value is None else f"{value:.3f}"


def summary(args, stats, data, fingerprints):
    h2, h3, proxy = stats
    lines = [
        "# Shenandoah H2 and H3 analysis", "",
        f"Approved hikes with usable geometry … {len(data)}",
        f"Resolved minor-variant flags … {sum(r['minor_variant_flag'] is not None for r in data)}",
        "",
        "All tests use Spearman rank correlation and a positive, one-sided permutation test.",
        f"Permutation draws … {args.permutations:,} with seed {args.seed}.",
        "The p-values below are unadjusted, and the decisions use a per-test threshold of .05.",
        "",
        "| Analysis | Hikes | Spearman ρ | One-sided p | Decision |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for row in (h2, h3, proxy):
        lines.append(f"| {row['test']} | {row['n']} | {show(row['spearman_rho'])} | "
                     f"{show(row['p_one_sided_positive'])} | {row['decision']} |")
    lines.extend([
        "",
        "**H2.** The predictor is median local terrain slope in degrees along the exported",
        "route. The source is USGS 3DEP elevation tile n39w079 at 1/3-arc-second resolution.",
        "A slope sample uses the surrounding 3 × 3 elevation cells and standardized",
        "along-route spacing of at most 30 m. The outcome is the absolute difference",
        "between the two published elevation-gain values in feet.",
        "",
        "**H3.** The planned predictor is a route-level flag for a documented minor",
        "variation in a parking approach, connector, turnaround, or viewpoint spur.",
        "The outcome is absolute published distance difference in miles. The formal test",
        "requires coded hikes both with and without a documented variant. Unclear flags",
        "are left out. Use route maps and directions while coding, without consulting",
        "published distance differences.",
        "",
        "**Exploratory alignment check.** The predictor is the 95th percentile",
        "horizontal distance to the nearest line in the NPS network augmented with",
        "the Appalachian Trail centerline. It can reflect map coverage, positional",
        "differences, or nearby trails. It does not identify the specific route variants",
        "required for H3.",
        "",
        "Some hikes share trail segments. Treat the p-values as exploratory because this",
        "can affect the exchangeability assumption of the permutation tests.",
        "",
        "## Input fingerprints",
        "",
    ])
    lines.extend(f"- {label} … {value}" for label, value in fingerprints.items() if value)
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True, help="per-hike-results.csv from the analysis")
    parser.add_argument("--slope-samples", type=Path, default=SLOPE_FILE)
    parser.add_argument("--geometry-review", type=Path, help="completed H3 geometry review checklist")
    parser.add_argument("--output", type=Path, required=True, help="new output folder")
    parser.add_argument("--permutations", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=20261208)
    args = parser.parse_args()
    if args.permutations < 1:
        parser.error("--permutations must be positive")
    fields = (
        "route_file", "route_name", "geometry_status", "nps_route_match", "alltrails_url",
        "nps_hike_url", "match_notes", "with_at_p95_to_nps_m",
        "distance_absolute_difference_mi", "gain_absolute_difference_ft",
    )
    try:
        results, results_hash = read_csv_snapshot(args.results, fields)
        slopes, slope_hash = route_slopes(args.slope_samples)
        variants, review_hash = reviewed_variants(args.geometry_review)
        data, review_sheet = make_rows(results, slopes, variants)
        stats = tests(data, args.permutations, args.seed)
        args.output.mkdir(parents=True, exist_ok=False)
        save_csv(args.output / "h2-h3-hike-metrics.csv", data)
        save_csv(args.output / "h2-h3-tests.csv", stats)
        save_csv(args.output / "h3-variant-review-template.csv", review_sheet)
        fingerprints = {"Published measurements": results_hash, "Terrain samples": slope_hash,
                        "H3 checklist": review_hash}
        (args.output / "h2-h3-summary.md").write_text(
            summary(args, stats, data, fingerprints), encoding="utf-8",
        )
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"H2 and H3 outputs saved to {args.output}")


if __name__ == "__main__":
    main()
