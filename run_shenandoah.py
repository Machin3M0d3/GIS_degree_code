#!/usr/bin/env python3
"""Reproduce the Shenandoah pilot from the original AllTrails exports."""

import argparse
import csv
import json
import shutil
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path, PurePosixPath
from statistics import median
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from compare_trail_geometry import ROUTE_SUFFIXES, THRESHOLDS, published_alltrails, read_json, run
from shenandoah_trails import normalized_name

PROJECT = Path(__file__).resolve().parent
DATA = PROJECT / "data"
DEFAULT_ROUTES = PROJECT / "GeoJsonHikes"
BASE_NETWORK = DATA / "nps-shenandoah.geojson"
AT_NETWORK = DATA / "appalachian-centerline.geojson"
DEFAULT_REFERENCES = DATA / "nps-reviewed-route-pairs.csv"
DEFAULT_ALLTRAILS = PROJECT / "alltrails_entry.csv"
SENSITIVITY_FIELDS = (
    *(f"pct_within_{threshold}m" for threshold in THRESHOLDS),
    "median_to_nps_m",
    "p95_to_nps_m",
)


def read_rows(path):
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def write_rows(path, rows):
    with path.open("x", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def resolve_alltrails(explicit_path):
    if explicit_path is not None:
        return explicit_path
    candidates = (
        DEFAULT_ALLTRAILS,
        DATA / DEFAULT_ALLTRAILS.name,
        PROJECT / "alltrails-entry.csv",
        DATA / "alltrails-entry.csv",
    )
    for path in candidates:
        if path.is_file():
            return path
    archived = sorted(DATA.glob("alltrails-observed-*.csv"))
    if len(archived) == 1:
        return archived[0]
    if archived:
        raise ValueError("Multiple dated AllTrails CSVs found. Select one with --alltrails.")
    raise ValueError("Put alltrails_entry.csv beside the script or select a CSV with --alltrails.")


@contextmanager
def route_sources(path):
    if path.is_dir():
        yield (
            (item.name, lambda item=item: item.open("rb"))
            for item in path.rglob("*") if item.is_file()
        )
        return
    if path.suffix.casefold() != ".zip":
        raise ValueError("Provide a ZIP archive or a folder of AllTrails exports")
    with ZipFile(path) as archive:
        yield (
            (PurePosixPath(item.filename).name, lambda item=item: archive.open(item))
            for item in archive.infolist()
            if not item.is_dir()
        )


def stage_routes(source, references, destination):
    by_name = {}
    for row in references:
        for filename in (row["original_export"], row["route_file"]):
            key = normalized_name(Path(filename).stem)
            if key in by_name and by_name[key] is not row:
                raise ValueError(f"Ambiguous filename in reference table: {filename}")
            by_name[key] = row

    available, ignored, outside = {}, [], []
    destination.mkdir()
    with route_sources(source) as members:
        for filename, opener in members:
            if Path(filename).suffix.casefold() not in ROUTE_SUFFIXES or filename.startswith("."):
                continue
            key = normalized_name(Path(filename).stem)
            row = by_name.get(key)
            if row is None:
                ignored.append(filename)
                continue
            if row.get("review_priority") == "outside_study":
                outside.append(filename)
                continue
            canonical = Path(row["route_file"])
            if canonical.name != row["route_file"] or canonical.suffix.casefold() not in ROUTE_SUFFIXES:
                raise ValueError(f"Invalid route_file in reference table: {row['route_file']}")
            if canonical.name in available:
                raise ValueError(f"Multiple exports matched {canonical.name}")
            # Preserve the input extension so the analyzer uses the correct parser.
            target = destination / (canonical.stem + Path(filename).suffix.lower())
            with opener() as original, target.open("xb") as output:
                shutil.copyfileobj(original, output)
            available[canonical.name] = {**row, "route_file": target.name}

    if not available:
        raise ValueError("No Shenandoah exports matched the reference table")
    missing = [
        row["original_export"] for row in references
        if row.get("review_priority") != "outside_study" and row["route_file"] not in available
    ]
    return list(available.values()), ignored, outside, missing


def combine_networks(destination):
    park = read_json(BASE_NETWORK)
    appalachian = read_json(AT_NETWORK)
    for feature in appalachian["features"]:
        fid = feature["properties"]["FID"]
        feature["properties"]["OBJECTID"] = f"AT-{fid}"
        feature["properties"]["TRLNAME"] = "Appalachian Trail (NPS/ATC centerline)"
    park["features"].extend(appalachian["features"])
    park["source_layer"] += " plus " + appalachian["source_layer"]
    destination.write_text(json.dumps(park), encoding="utf-8")
    return appalachian


def analyze(args, work):
    references = read_rows(args.references)
    staged, ignored, outside, missing = stage_routes(args.routes, references, work / "routes")
    reference_path = work / "reference.csv"
    write_rows(reference_path, staged)
    alltrails_source = resolve_alltrails(args.alltrails)
    snapshot_path = work / "alltrails-input.csv"
    snapshot = alltrails_source.read_bytes()
    snapshot_path.write_bytes(snapshot)
    route_keys = {normalized_name(Path(row["route_file"]).stem) for row in staged}
    alltrails_rows = [row for key, row in published_alltrails(snapshot_path).items()
                     if key in route_keys]
    alltrails_path = None
    if alltrails_rows:
        alltrails_path = work / "alltrails.csv"
        write_rows(alltrails_path, alltrails_rows)
    combined_path = work / "combined.geojson"
    appalachian = combine_networks(combined_path)
    for key, network in (("park", BASE_NETWORK), ("with-at", combined_path)):
        run(argparse.Namespace(
            routes=work / "routes",
            nps=network,
            alltrails=alltrails_path,
            references=reference_path,
            output=work / key,
            spacing=10.0,
        ))

    park = read_rows(work / "park" / "route_comparison.csv")
    with_at = {row["route_file"]: row for row in read_rows(work / "with-at" / "route_comparison.csv")}
    metadata = {row["route_file"]: row for row in staged}
    rows = [
        {
            "original_export": metadata[route["route_file"]]["original_export"],
            "nps_hike": metadata[route["route_file"]]["nps_hike"],
            **route,
            **{
                f"with_at_{field}": with_at[route["route_file"]][field]
                for field in SENSITIVITY_FIELDS
            },
        }
        for route in park
    ]
    combined_summary = (work / "park" / "summary.md").read_text(encoding="utf-8")
    combined_summary += "\n## AllTrails input\n\n"
    combined_summary += f"- CSV filename … {alltrails_source.name}\n"
    combined_summary += f"- CSV SHA-256 … {sha256(snapshot).hexdigest()}\n"
    combined_summary += "\n## Appalachian Trail sensitivity check\n\n"
    combined_summary += f"- Supplemental centerline source … {appalachian['source_layer']}\n"
    combined_summary += f"- Supplemental download time (UTC) … {appalachian['retrieved_utc']}\n"
    for distance in THRESHOLDS:
        values = [
            float(row[f"with_at_pct_within_{distance}m"]) for row in rows
            if row["geometry_status"] == "ok"
        ]
        if values:
            combined_summary += f"- Median share within {distance} m … {median(values):.1f}%\n"
    for label, names in (
        ("Outside the study area", outside),
        ("Unrecognized exports", ignored),
        ("Known routes missing from this input", missing),
    ):
        if names:
            combined_summary += "\n" + label + "\n\n" + "".join(f"- {name}\n" for name in sorted(names))

    delivery = work / "delivery"
    delivery.mkdir()
    write_rows(delivery / "per-hike-results.csv", rows)
    shutil.copyfile(args.references, delivery / "route-review-and-exclusions.csv")
    shutil.copyfile(work / "park" / "nearest_nps_segments.csv", delivery / "nearest-nps-segments.csv")
    shutil.copyfile(work / "with-at" / "nearest_nps_segments.csv", delivery / "nearest-nps-and-at-segments.csv")
    (delivery / "summary.md").write_text(combined_summary, encoding="utf-8")
    # Publish only after both analyses and all output files are complete.
    delivery.rename(args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--routes", type=Path, default=DEFAULT_ROUTES,
        help="export folder or ZIP, defaults to GeoJsonHikes beside this script",
    )
    parser.add_argument("--output", required=True, type=Path, help="new output folder")
    parser.add_argument(
        "--alltrails", type=Path, help="AllTrails CSV, defaults to alltrails_entry.csv beside this script",
    )
    parser.add_argument("--references", type=Path, default=DEFAULT_REFERENCES)
    args = parser.parse_args()
    args.output = args.output.resolve()
    if args.output.exists():
        parser.error("Choose a new output folder to preserve your previous results")
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="shenandoah-", dir=args.output.parent) as temporary:
            analyze(args, Path(temporary))
    except (OSError, ValueError, KeyError, BadZipFile) as error:
        parser.exit(1, f"Error: {error}\n")
    print(f"Results saved to {args.output}")


if __name__ == "__main__":
    main()
