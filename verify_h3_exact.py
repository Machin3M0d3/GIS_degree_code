"""Reproduce the exact one-sided H3 permutation p-value from hike metrics."""

import argparse
import csv
from itertools import combinations
from pathlib import Path
from statistics import median


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metrics", type=Path)
    args = parser.parse_args()

    with args.metrics.open(encoding="utf-8-sig", newline="") as handle:
        pairs = [
            (int(row["minor_variant_flag"]), float(row["absolute_distance_difference_mi"]))
            for row in csv.DictReader(handle)
            if row["minor_variant_flag"] in {"0", "1"}
            and row["absolute_distance_difference_mi"]
        ]

    distances = sorted(distance for _, distance in pairs)
    variant_count = sum(flag for flag, _ in pairs)
    if not 0 < variant_count < len(pairs):
        parser.error("At least one hike is required in each resolved variant group.")

    # Spearman correlation is monotonic in the variant group's distance rank sum
    # when the group sizes and distance ranks are held fixed.
    ranks = [
        1 + sum(value < distance for value in distances) + (distances.count(distance) - 1) / 2
        for _, distance in pairs
    ]
    observed_rank_sum = sum(rank for rank, (flag, _) in zip(ranks, pairs) if flag)
    at_least_as_large = total = 0
    for assigned_ranks in combinations(ranks, variant_count):
        total += 1
        at_least_as_large += sum(assigned_ranks) >= observed_rank_sum

    for group in (0, 1):
        values = [distance for flag, distance in pairs if flag == group]
        print(f"Variant flag {group}: n={len(values)}, median absolute difference={median(values):g} mi")
    print(f"Exact one-sided p = {at_least_as_large}/{total} = {at_least_as_large / total:.6f}")


if __name__ == "__main__":
    main()
