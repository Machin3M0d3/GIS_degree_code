#!/usr/bin/env python3
"""Test whether AllTrails activity counts are associated with smaller NPS differences."""

import argparse
import csv
import math
import random
import re
from hashlib import sha256
from io import StringIO
from pathlib import Path
from urllib.parse import urlsplit

OUTCOMES = (
    ("Distance", "distance_absolute_difference_mi", "mi"),
    ("Elevation gain", "gain_absolute_difference_ft", "ft"),
)
COUNT_PATTERN = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)")


def read_csv_snapshot(path, required):
    data = path.read_bytes()
    reader = csv.DictReader(StringIO(data.decode("utf-8-sig"), newline=""))
    missing = sorted(set(required) - set(reader.fieldnames or ()))
    if missing:
        raise ValueError(f"{path.name} is missing column(s): {', '.join(missing)}")
    rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Malformed CSV rows in {path.name}")
    return rows, sha256(data).hexdigest()


def trail_id(url):
    parts = urlsplit(url.strip())
    if parts.hostname not in {"alltrails.com", "www.alltrails.com"}:
        raise ValueError(f"Expected an AllTrails trail URL, got {url!r}")
    path = parts.path.casefold().split("/")
    if "trail" not in path or len(path[path.index("trail") + 1:]) < 2:
        raise ValueError(f"Expected an AllTrails trail page URL, got {url!r}")
    return "/".join(path[path.index("trail") + 1:]).rstrip("/")


def activity_counts(rows, column):
    counts = {}
    for row in rows:
        key = trail_id(row["trail_url"])
        if key in counts:
            raise ValueError(f"Duplicate activity row for {key}")
        raw = row[column].strip()
        if raw and COUNT_PATTERN.fullmatch(raw) is None:
            raise ValueError(f"Expected a whole-number activity count for {key}, got {raw!r}")
        counts[key] = int(raw.replace(",", "")) if raw else None
    return counts


def hypothesis_rows(results, counts):
    matched = {}
    for row in results:
        if row["nps_route_match"] != "approved":
            continue
        key = trail_id(row["alltrails_url"])
        if key in matched:
            raise ValueError(f"Duplicate approved comparison for {key}")
        matched[key] = row
    joined = []
    for key, row in sorted(matched.items()):
        errors = {}
        for _, field, _ in OUTCOMES:
            raw = row[field].strip()
            value = float(raw) if raw else None
            if value is not None and (not math.isfinite(value) or value < 0):
                raise ValueError(f"Invalid absolute difference for {key}: {raw!r}")
            errors[field] = value
        joined.append({
            "route_name": row["route_name"],
            "alltrails_url": row["alltrails_url"],
            "activity_count": counts.get(key),
            **errors,
        })
    return joined


def centered_ranks(values):
    ordered = sorted(enumerate(values), key=lambda entry: entry[1])
    ranks = [0.0] * len(values)
    mean = (len(values) + 1) / 2
    i = 0
    while i < len(values):
        end = i + 1
        while end < len(values) and ordered[end][1] == ordered[i][1]:
            end += 1
        rank = (i + 1 + end) / 2 - mean
        for original, _ in ordered[i:end]:
            ranks[original] = rank
        i = end
    return ranks


def spearman_permutation(pairs, permutations, seed):
    if len(pairs) < 3:
        return None, None, None
    x, y = zip(*pairs)
    xr, yr = centered_ranks(x), centered_ranks(y)
    denominator = math.sqrt(sum(v*v for v in xr) * sum(v*v for v in yr))
    if not denominator:
        return None, None, None

    def product(right):
        return sum(a*b for a, b in zip(xr, right))

    observed = product(yr)
    rng = random.Random(seed)
    shuffled = yr[:]
    less = two_sided = 0
    for _ in range(permutations):
        rng.shuffle(shuffled)
        score = product(shuffled)
        less += score <= observed
        two_sided += abs(score) >= abs(observed)
    return observed / denominator, (less + 1) / (permutations + 1), (two_sided + 1) / (permutations + 1)


def holm(outcomes):
    valid = sorted(
        (r for r in outcomes if r["p_one_sided"] is not None),
        key=lambda row: row["p_one_sided"],
    )
    adjusted = 0.0
    for i, row in enumerate(valid):
        adjusted = max(adjusted, (len(outcomes) - i) * row["p_one_sided"])
        row["p_holm"] = min(1.0, adjusted)


def analyze(joined, permutations, seed):
    results = []
    for outcome, field, unit in OUTCOMES:
        pairs = [(r["activity_count"], r[field]) for r in joined
                 if r["activity_count"] is not None and r[field] is not None]
        rho, one, two = spearman_permutation(pairs, permutations, seed)
        results.append({
            "outcome": outcome, "unit": unit, "n": len(pairs), "spearman_rho": rho,
            "p_one_sided": one, "p_holm": None, "p_two_sided_unadjusted": two,
        })
    holm(results)
    return results


def save_csv(path, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def show(value):
    return "—" if value is None else f"{value:.3f}"


def plot_activity(joined, outcomes, output):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.ticker import StrMethodFormatter

    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.7), sharex=True, layout="constrained")
    counts = [row["activity_count"] for row in joined if row["activity_count"] is not None]
    scale = "log" if all(counts) else "symlog"
    for ax, (name, field, unit), test in zip(axes, OUTCOMES, outcomes):
        pairs = [(row["activity_count"], row[field]) for row in joined
                 if row["activity_count"] is not None and row[field] is not None]
        if pairs:
            x, y = zip(*pairs)
            ax.scatter(x, y, s=39, color="#176a60", alpha=.78, edgecolors="white", linewidth=.5)
        ax.set_xscale(scale)
        ax.set(
            title=f"{name}  ·  n = {test['n']}  ·  ρ = {show(test['spearman_rho'])}",
            xlabel=f"AllTrails activities ({scale} scale)", ylabel=f"Absolute difference ({unit})",
        )
        ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.grid(axis="y", alpha=.21)
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(output / "activity-count-and-absolute-differences.png", dpi=300, facecolor="white")
    plt.close(fig)


def report(args, joined, outcomes, results_hash, activity_hash):
    lines = [
        "# AllTrails activity-count hypothesis tests", "",
        f"Approved route pairs available … {len(joined)}",
        f"Approved pairs with an activity count … {sum(r['activity_count'] is not None for r in joined)}",
        f"Activity column selected … `{args.activity_column}`",
        f"Input results … `{args.results.name}` (SHA-256 `{results_hash}`)",
        f"Input activity counts … `{args.activities.name}` (SHA-256 `{activity_hash}`)",
        "",
        "Each test uses one matched hike per row and absolute AllTrails–NPS differences.",
        "The directional alternative predicts that more displayed activities are associated",
        "with smaller differences, so a negative Spearman correlation is in the predicted",
        "direction. The analysis ranks ties using their average rank.",
        f"One-sided p-values use {args.permutations:,} random permutations (seed {args.seed}).",
        "Holm adjustment covers the two planned outcomes. The CSV also includes the unadjusted",
        "two-sided p-values. The decision threshold for Holm-adjusted p-values is .05.",
        "",
        "| Outcome | Pairs | Spearman ρ | One-sided p | Holm-adjusted p | Decision |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in outcomes:
        adjusted = row["p_holm"]
        decision = ("Insufficient variation or pairs" if adjusted is None else
                    "Supports the predicted association" if adjusted < .05 else "Fail to reject H₀")
        lines.append(
            f"| {row['outcome']} | {row['n']} | {show(row['spearman_rho'])} | "
            f"{show(row['p_one_sided'])} | {show(adjusted)} | {decision} |"
        )
    lines.extend([
        "",
        "Displayed activity count is a route-level proxy for recorded activity. The analysis",
        "does not identify the number of tracks AllTrails used to create the published route.",
        "Interpret the tests as exploratory. Some hikes share trail segments, which can",
        "violate the exchangeability assumption used for the permutation p-values.",
        "",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True, help="per-hike-results.csv")
    parser.add_argument("--activities", type=Path, required=True, help="CSV with trail_url and activity counts")
    parser.add_argument("--activity-column", default="activities_count",
                        help="name of the column confirmed to contain displayed activity counts")
    parser.add_argument("--output", type=Path, required=True, help="new output folder")
    parser.add_argument("--permutations", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=20261208)
    parser.add_argument("--figure", action="store_true", help="also save a 300 dpi scatterplot (requires Matplotlib)")
    args = parser.parse_args()
    if args.permutations < 1:
        parser.error("--permutations must be positive")
    try:
        fields = ("route_name", "alltrails_url", "nps_route_match", *(f for _, f, _ in OUTCOMES))
        results, results_hash = read_csv_snapshot(args.results, fields)
        activities, activity_hash = read_csv_snapshot(args.activities, ("trail_url", args.activity_column))
        joined = hypothesis_rows(results, activity_counts(activities, args.activity_column))
        if not any(row["activity_count"] is not None for row in joined):
            raise ValueError("No approved routes have a linked activity count")
        outcomes = analyze(joined, args.permutations, args.seed)
        args.output.mkdir(parents=True, exist_ok=False)
        save_csv(args.output / "activity-hike-pairs.csv", joined)
        save_csv(args.output / "activity-tests.csv", outcomes)
        (args.output / "activity-summary.md").write_text(
            report(args, joined, outcomes, results_hash, activity_hash), encoding="utf-8",
        )
        if args.figure:
            plot_activity(joined, outcomes, args.output)
    except (OSError, ValueError, KeyError, ImportError) as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"Activity-count results saved to {args.output}")


if __name__ == "__main__":
    main()
