#!/usr/bin/env python3
"""Download ArcGIS trail lines and compare reviewed routes using Python 3.10+.

Run with --help for commands. See README.md for the input fields and workflow.
"""

import argparse
import csv
import json
import math
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

NPS_LAYER = (
    "https://mapservices.nps.gov/arcgis/rest/services/NationalDatasets/"
    "NPS_Public_Trails_Geographic/FeatureServer/0"
)
METRIC_FIELDS = ("distance", "distance_unit", "elevation_gain", "gain_unit")
CROWD_FIELDS = (
    "platform", "route_id", "route_name", "route_type", "source_url", "collected_date",
    *METRIC_FIELDS, "contribution_count", "contribution_type", "count_window",
)
OPTIONAL_CROWD_FIELDS = ("review_count",)
ALLTRAILS_FIELDS = (
    "trail_url", "route_name", "route_type", "distance_mi", "elevation_gain_ft",
    "review_count", "observed_date",
)
ALLTRAILS_PATH = re.compile(
    r"/(?:[a-z]{2}(?:-[a-z]{2})?/)?(?:explore/)?(trail/[a-z]{2}/(?:[a-z0-9-]+/)*[a-z0-9-]+)/?"
)
PLAIN_NUMBER = r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)"
REFERENCE_DETAILS = (
    "reference_id", "reference_name", "reference_source",
    "reference_distance_method", "reference_gain_method",
)
REFERENCE_FIELDS = (*REFERENCE_DETAILS, *METRIC_FIELDS)
MATCH_FIELDS = ("platform", "route_id", "reference_id", "match_status", "match_notes")
ERROR_FIELDS = (
    "distance_difference_m", "distance_absolute_error_m", "distance_absolute_error_pct",
    "gain_difference_m", "gain_absolute_error_m", "gain_absolute_error_pct",
)
UNIT_TO_METERS = {"m": 1.0, "km": 1000.0, "ft": 0.3048, "mi": 1609.344}


def arcgis_query(layer, **parameters):
    url = f"{layer}/query?{urlencode(parameters)}"
    request = Request(url, headers={"User-Agent": "ShenandoahTrailResearch/1.0"})
    with urlopen(request, timeout=30) as response:
        data = json.load(response)
    if "error" in data:
        error = data["error"]
        raise ValueError(f"ArcGIS query failed ({error['code']}): {error['message']}")
    return data


def download_layer(args):
    layer = args.layer.rstrip("/")
    parts = urlsplit(layer)
    if parts.scheme != "https" or not parts.netloc or parts.query or parts.fragment:
        raise ValueError("--layer must be an HTTPS ArcGIS layer URL without query parameters")
    where = args.where or ("UNITCODE = 'SHEN'" if layer == NPS_LAYER else "1=1")
    catalog = arcgis_query(layer, where=where, returnIdsOnly="true", f="json")
    ids = sorted(catalog["objectIds"] or [])
    id_field = catalog["objectIdFieldName"]
    features = []
    for start in range(0, len(ids), 100):
        batch = ids[start:start + 100]
        response = arcgis_query(
            layer, objectIds=",".join(map(str, batch)), outFields="*",
            returnGeometry="true", returnZ="false", outSR=4326, f="geojson",
        )
        returned = response["features"]
        returned_ids = sorted(feature["properties"][id_field] for feature in returned)
        if returned_ids != batch:
            raise ValueError("ArcGIS returned incomplete or duplicate records. Retry the download.")
        features.extend(returned)
    data = {
        "type": "FeatureCollection",
        "features": features,
        "source_layer": layer,
        "source_filter": where,
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
    }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False)
    print(f"Downloaded {len(features)} ArcGIS features to {args.output}")


def write_csv(path, fields, rows):
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def make_templates(args):
    args.directory.mkdir(parents=True, exist_ok=True)
    templates = {
        "crowd.csv": CROWD_FIELDS,
        "reference.csv": REFERENCE_FIELDS,
        "matches.csv": MATCH_FIELDS,
    }
    for name in templates:
        if (args.directory / name).exists():
            raise ValueError(f"{args.directory / name} already exists")
    for name, fields in templates.items():
        write_csv(args.directory / name, fields, [])
    print(f"Created three CSV templates in {args.directory}")


def export_reference(args):
    data = json.loads(args.geojson.read_text(encoding="utf-8-sig"))
    if data.get("type") != "FeatureCollection":
        raise ValueError("Expected a GeoJSON FeatureCollection")
    rows, seen = [], set()
    for feature in data["features"]:
        if (feature.get("geometry") or {}).get("type") not in {"LineString", "MultiLineString"}:
            raise ValueError("Reference GeoJSON must contain route lines")
        properties = feature["properties"]
        raw_id = properties[args.id_field]
        ref_id = "" if raw_id is None else str(raw_id).strip()
        if not ref_id or ref_id in seen:
            raise ValueError(f"Missing or duplicate reference route ID {ref_id!r}")
        seen.add(ref_id)
        row = {
            "reference_id": ref_id,
            "reference_name": properties[args.name_field],
            "reference_source": args.source,
            "reference_distance_method": args.distance_method,
            "reference_gain_method": args.gain_method,
            "distance": properties[args.distance_field] if args.distance_field else None,
            "distance_unit": args.distance_unit,
            "elevation_gain": properties[args.gain_field] if args.gain_field else None,
            "gain_unit": args.gain_unit,
        }
        rows.append(row)
    write_csv(args.output, REFERENCE_FIELDS, rows)
    print(f"Exported {len(rows)} reference records to {args.output}")


def read_csv(path, fields, key_fields, optional_fields=()):
    indexed = {}
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        missing = set(fields) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing columns {', '.join(sorted(missing))}")
        for number, row in enumerate(reader, 2):
            if None in row or any(row[field] is None for field in fields):
                raise ValueError(f"{path}:{number}: wrong number of values")
            clean = {field: row[field].strip() for field in fields}
            clean.update({field: (row.get(field) or "").strip() for field in optional_fields})
            key = tuple(clean[field] for field in key_fields)
            if any(not value for value in key) or key in indexed:
                raise ValueError(f"{path}:{number}: missing or duplicate ID {key}")
            indexed[key] = clean
    return indexed


def alltrails_route(url, label):
    parts = urlsplit(url)
    match = ALLTRAILS_PATH.fullmatch(parts.path)
    if (parts.scheme not in {"http", "https"}
            or parts.netloc.casefold() not in {"alltrails.com", "www.alltrails.com"}
            or not match):
        raise ValueError(f"{label}: enter the full AllTrails trail page URL")
    path = match.group(1)
    return path.removeprefix("trail/"), f"https://www.alltrails.com/{path}"


def manual_number(value, label, *, decimal=False):
    if not value:
        return ""
    pattern = PLAIN_NUMBER + (r"(?:\.[0-9]+)?" if decimal else "")
    if not re.fullmatch(pattern, value):
        raise ValueError(f"{label}: enter a nonnegative number without units or abbreviations")
    return value.replace(",", "")


def observation_date(value, label):
    for date_format in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(value, date_format).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"{label}: enter the date you observed the listing as YYYY-MM-DD")


def normalized_name(name):
    return " ".join("".join(char if char.isalnum() else " " for char in name.casefold()).split())


def prepare_alltrails(args):
    entries = read_csv(args.input, ALLTRAILS_FIELDS, ("trail_url",))
    if not entries:
        raise ValueError(f"{args.input}: enter at least one AllTrails route")
    reference_by_name = defaultdict(list)
    if args.reference:
        reference = read_csv(args.reference, ("reference_id", "reference_name"), ("reference_id",))
        for row in reference.values():
            reference_by_name[normalized_name(row["reference_name"])].append(row["reference_id"])

    crowd, matches, seen = [], [], set()
    for entry in entries.values():
        label = entry["route_name"] or entry["trail_url"]
        route_id, source_url = alltrails_route(entry["trail_url"], label)
        if route_id in seen:
            raise ValueError(f"Duplicate AllTrails route after removing URL parameters: {source_url}")
        if not all(entry[field] for field in ("route_name", "route_type")):
            raise ValueError(f"{label}: enter the route name and type")
        seen.add(route_id)
        distance = manual_number(entry["distance_mi"], f"{label} distance", decimal=True)
        gain = manual_number(entry["elevation_gain_ft"], f"{label} gain", decimal=True)
        route_key = {"platform": "AllTrails", "route_id": route_id}
        crowd.append({
            **route_key, "route_name": entry["route_name"], "route_type": entry["route_type"],
            "source_url": source_url, "collected_date": observation_date(entry["observed_date"], label),
            "distance": distance, "distance_unit": "mi" if distance else "",
            "elevation_gain": gain, "gain_unit": "ft" if gain else "",
            "review_count": manual_number(entry["review_count"], f"{label} review count"),
        })
        candidates = reference_by_name.get(normalized_name(entry["route_name"]), [])
        note = "Verify path, start, finish, and direction before approving."
        if candidates:
            note = f"Same-name reference IDs: {', '.join(candidates)}. {note}"
        matches.append({
            **route_key, "reference_id": candidates[0] if len(candidates) == 1 else "",
            "match_status": "pending", "match_notes": note,
        })

    args.directory.mkdir(parents=True, exist_ok=True)
    crowd_path, matches_path = (args.directory / name for name in ("crowd.csv", "matches.csv"))
    for path in (crowd_path, matches_path):
        if path.exists():
            raise ValueError(f"{path} already exists; choose a new output directory")
    write_csv(crowd_path, (*CROWD_FIELDS, *OPTIONAL_CROWD_FIELDS), crowd)
    write_csv(matches_path, MATCH_FIELDS, matches)
    suggested = sum(bool(row["reference_id"]) for row in matches)
    print(f"Prepared {len(crowd)} routes and {suggested} unique name suggestions in {args.directory}")


def to_meters(value, unit, label):
    if not value:
        return None
    try:
        amount = float(value) * UNIT_TO_METERS[unit.casefold()]
    except (ValueError, KeyError):
        raise ValueError(f"{label}: enter a number with unit m, km, ft, or mi") from None
    if not math.isfinite(amount) or amount < 0:
        raise ValueError(f"{label}: expected a finite, nonnegative measurement")
    return amount


def measurements(row, label):
    return (
        to_meters(row["distance"], row["distance_unit"], f"{label} distance"),
        to_meters(row["elevation_gain"], row["gain_unit"], f"{label} elevation gain"),
    )


def errors(crowd, reference):
    if crowd is None or reference is None:
        return (None, None, None)
    difference = crowd - reference
    absolute = abs(difference)
    percentage = absolute / reference * 100 if reference else None
    return tuple(round(value, 6) if value is not None else None
                 for value in (difference, absolute, percentage))


def compare(args):
    route_key = ("platform", "route_id")
    crowd = read_csv(args.crowd, CROWD_FIELDS, route_key, OPTIONAL_CROWD_FIELDS)
    reference = read_csv(args.reference, REFERENCE_FIELDS, ("reference_id",))
    matches = read_csv(args.matches, MATCH_FIELDS, route_key)
    reference_metrics = {key: measurements(row, key) for key, row in reference.items()}
    for key, match in matches.items():
        if key not in crowd:
            raise ValueError(f"Match has an unknown crowdsourced route ID: {key}")
        status = match["match_status"]
        if status not in {"approved", "pending", "rejected"}:
            raise ValueError(f"{key}: match_status must be approved, pending, or rejected")
        ref_key = (match["reference_id"],)
        if (ref_key[0] or status == "approved") and ref_key not in reference:
            raise ValueError(f"{key}: unknown reference ID {ref_key[0]!r}")

    output, approved_refs = [], set()
    for key, route in crowd.items():
        count = route["contribution_count"]
        if count and (not count.isascii() or not count.isdecimal()
                      or not route["contribution_type"]):
            raise ValueError(f"{key}: a contribution count needs an integer and count type")
        distance, gain = measurements(route, key)
        match = matches.get(key, {})
        status = match.get("match_status", "unmatched")
        ref_key = (match.get("reference_id", ""),)
        row = {**route, "match_status": status, "match_notes": match.get("match_notes", ""),
               "reference_id": ref_key[0]}
        if ref_key[0]:
            row.update({f"reference_{field}": reference[ref_key][field]
                        for field in METRIC_FIELDS})
            row.update({field: reference[ref_key][field] for field in REFERENCE_DETAILS})
        if status == "approved":
            approved_refs.add(ref_key)
            ref_distance, ref_gain = reference_metrics[ref_key]
            row.update(zip(ERROR_FIELDS, (*errors(distance, ref_distance), *errors(gain, ref_gain))))
        output.append(row)

    for ref_key, ref in reference.items():
        if ref_key not in approved_refs:
            output.append({
                "match_status": "reference_without_approved_match",
                **{field: ref[field] for field in REFERENCE_DETAILS},
                **{f"reference_{field}": ref[field] for field in METRIC_FIELDS},
            })

    fields = (*CROWD_FIELDS, *OPTIONAL_CROWD_FIELDS, "match_status", "match_notes", *REFERENCE_DETAILS,
              *(f"reference_{field}" for field in METRIC_FIELDS), *ERROR_FIELDS)
    write_csv(args.output, fields, output)
    approved = sum(row["match_status"] == "approved" for row in output)
    print(f"Wrote {len(output)} rows ({approved} approved route pairs) to {args.output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    download = subcommands.add_parser("download", help="download ArcGIS line features as GeoJSON")
    download.add_argument("--layer", default=NPS_LAYER, help="ArcGIS layer URL ending in its layer ID")
    download.add_argument("--where", help="ArcGIS filter. Defaults to SHEN for the NPS layer.")
    download.add_argument("--output", type=Path, required=True)
    download.set_defaults(run=download_layer)
    templates = subcommands.add_parser("templates", help="create three input CSV templates")
    templates.add_argument("directory", type=Path)
    templates.set_defaults(run=make_templates)
    alltrails = subcommands.add_parser("alltrails-prepare", help="prepare hand-collected AllTrails rows")
    alltrails.add_argument("--input", type=Path, required=True, help="completed alltrails-entry.csv")
    alltrails.add_argument("--reference", type=Path, help="reference.csv for name suggestions")
    alltrails.add_argument("--directory", type=Path, required=True, help="folder for crowd.csv and matches.csv")
    alltrails.set_defaults(run=prepare_alltrails)
    reference = subcommands.add_parser(
        "reference-csv", help="copy IDs and measured reference attributes from a GeoJSON"
    )
    for name in ("geojson", "output"):
        reference.add_argument(f"--{name}", type=Path, required=True)
    for name in ("id-field", "name-field", "source"):
        reference.add_argument(f"--{name}", required=True)
    for metric in ("distance", "gain"):
        reference.add_argument(f"--{metric}-field")
        reference.add_argument(f"--{metric}-unit", choices=UNIT_TO_METERS)
        reference.add_argument(f"--{metric}-method", default="")
    reference.set_defaults(run=export_reference)
    comparison = subcommands.add_parser("compare", help="compare manually reviewed route pairs")
    for name in ("crowd", "reference", "matches", "output"):
        comparison.add_argument(f"--{name}", type=Path, required=True)
    comparison.set_defaults(run=compare)
    args = parser.parse_args()
    if args.command == "reference-csv":
        for metric in ("distance", "gain"):
            if bool(getattr(args, f"{metric}_field")) != bool(getattr(args, f"{metric}_unit")):
                parser.error(f"--{metric}-field and --{metric}-unit must be supplied together")
    try:
        args.run(args)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
