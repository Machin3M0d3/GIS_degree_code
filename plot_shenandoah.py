#!/usr/bin/env python3
"""Create paper figures from per-hike-results.csv."""

import argparse
import csv
import math
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator, PercentFormatter

PARK = "#4b6478"
AT = "#137362"
NEGATIVE = "#35688e"
POSITIVE = "#a35221"
NEUTRAL = "#53616a"
THRESHOLDS = (10, 25, 50)
DIFFERENCE_FIELDS = ("distance_difference_mi", "gain_difference_ft")


def read_results(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def save_figure(fig, output, basename):
    fig.savefig(output / f"{basename}.png", dpi=300, facecolor="white")
    fig.savefig(output / f"{basename}.svg", facecolor="white")
    plt.close(fig)


def alignment_figure(routes, output):
    usable = [row for row in routes if row["geometry_status"] == "ok"]
    if not usable:
        raise ValueError("The results CSV has no usable geometry rows")
    fig, ax = plt.subplots(figsize=(7.8, 4.1))
    groups = (
        ("NPS park inventory", "", PARK, -0.17),
        ("Park inventory + Appalachian Trail", "with_at_", AT, 0.17),
    )
    for label, prefix, color, offset in groups:
        statistics = [
            median(float(row[f"{prefix}pct_within_{threshold}m"]) for row in usable)
            for threshold in THRESHOLDS
        ]
        bars = ax.bar(
            [j + offset for j in range(len(THRESHOLDS))], statistics, width=0.30,
            color=color, label=label, zorder=3,
        )
        ax.bar_label(bars, labels=[f"{value:.1f}%" for value in statistics], padding=3)
    ax.set(
        xticks=range(len(THRESHOLDS)), xticklabels=[f"{n} m" for n in THRESHOLDS],
        xlabel="Distance to nearest mapped line", ylim=(0, 110),
        ylabel="Median share of route samples",
    )
    ax.set_yticks(range(0, 101, 25))
    ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.04), ncol=2, frameon=False)
    ax.grid(axis="y", color="#dce3e6", zorder=0)
    ax.tick_params(length=0, pad=5)
    fig.subplots_adjust(left=0.13, right=0.97, top=0.81, bottom=0.17)
    save_figure(fig, output, "figure-1-route-alignment")
    return len(usable)


def numeric_or_missing(text):
    if not text:
        return None
    number = float(text)
    if not math.isfinite(number):
        raise ValueError(f"Expected a finite measurement difference, got {text!r}")
    return number


def measurement_figure(routes, output):
    pairs = []
    for row in routes:
        if row["nps_route_match"] != "approved":
            continue
        values = tuple(numeric_or_missing(row[field]) for field in DIFFERENCE_FIELDS)
        if any(value is not None for value in values):
            pairs.append((row["nps_hike"] or row["route_name"] or row["route_file"], values))
    if not pairs:
        return 0, 0

    pairs.sort(key=lambda pair: (pair[1][1] is None, pair[1][1] or 0, pair[0]))
    height = max(4.5, 2.0 + 0.27 * len(pairs))
    fig, axes = plt.subplots(1, 2, sharey=True, figsize=(10.3, height))
    counts = []
    for column, (ax, title, axis_label) in enumerate(zip(
        axes,
        ("A. Distance", "B. Elevation gain"),
        ("Published distance difference (mi)", "Published elevation-gain difference (ft)"),
    )):
        observed = [(i, values[column]) for i, (_, values) in enumerate(pairs)
                    if values[column] is not None]
        counts.append(len(observed))
        maximum = max((abs(value) for _, value in observed), default=0)
        extent = max(maximum * 1.15, (0.1, 1)[column])
        ax.axvline(0, color="#5f676d", linewidth=1.0, linestyle="--", zorder=2)
        for y, value in observed:
            color = NEGATIVE if value < 0 else POSITIVE if value > 0 else NEUTRAL
            ax.plot([0, value], [y, y], color=color, linewidth=1.3, zorder=3)
            ax.scatter(value, y, s=35, color=color, edgecolor="white", linewidth=0.35, zorder=4)
        ax.set(title=title, xlabel=axis_label, xlim=(-extent, extent))
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#e7ebed", linewidth=0.7)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=6, integer=bool(column)))
        ax.tick_params(axis="both", length=0, pad=5)
    axes[0].set_yticks(range(len(pairs)), [label for label, _ in pairs], fontsize=9)
    axes[0].invert_yaxis()
    fig.subplots_adjust(left=0.31, right=0.97, top=0.91, bottom=0.11, wspace=0.18)
    save_figure(fig, output, "figure-2-published-differences")
    return tuple(counts)


def create_figures(routes, output):
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.spines.left": False, "axes.spines.bottom": False,
        "svg.fonttype": "none",
    })
    output.mkdir(parents=True, exist_ok=False)
    n = alignment_figure(routes, output)
    n_distance, n_gain = measurement_figure(routes, output)
    lines = [
        "# Figure captions", "",
        "**Figure 1**", "", "*AllTrails Route Alignment by Reference Network*",
        "", f"*Note.* Bars show the median of the per-hike percentages across {n} hikes.",
        "Percentages represent route sample points within each distance threshold. The same",
        "AllTrails routes were compared with the NPS park inventory alone and with the",
        "Appalachian Trail centerline added.", "",
    ]
    if n_distance or n_gain:
        lines.extend([
            "**Figure 2**", "", "*Differences in Published Trail Distance and Elevation Gain*",
            "", f"*Note.* The panels include {n_distance} distance pairs and {n_gain} elevation-gain pairs.",
            "Each point is the published AllTrails value minus the NPS value for one matched hike.",
            "The dashed line marks agreement at the displayed precision. Positive values indicate",
            "that AllTrails reported a larger measurement.", "",
        ])
    (output / "figure-captions.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", required=True, type=Path, help="per-hike-results.csv from the analysis")
    parser.add_argument("--output", required=True, type=Path, help="new figure folder")
    args = parser.parse_args()
    try:
        create_figures(read_results(args.results), args.output)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"Figures and captions saved to {args.output}")


if __name__ == "__main__":
    main()
