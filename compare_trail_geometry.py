#!/usr/bin/env python3
"""Compare AllTrails route GeoJSON exports against a local NPS trail inventory."""

import argparse
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from shenandoah_trails import (
    ALLTRAILS_FIELDS, alltrails_route, normalized_name, read_csv, to_meters, write_csv,
)

REFERENCE_FIELDS = (
    "route_file", "match_status", "nps_distance_mi", "nps_gain_ft", "nps_url", "match_notes",
)
THRESHOLDS = (10, 25, 50)
DEFAULT_STEP_M = 10.0
HERE = Path(__file__).resolve().parent
# WGS 84 east-north tangent plane centered on Shenandoah National Park.
LAT0, LON0 = map(math.radians, (38.53, -78.46))
SIN_LAT, COS_LAT = math.sin(LAT0), math.cos(LAT0)
SIN_LON, COS_LON = math.sin(LON0), math.cos(LON0)
WGS84_A = 6378137.0
WGS84_E2 = 0.0066943799901413165
ROUTE_SUFFIXES = {".geojson", ".json", ".js"}
IDENTIFIER = r"[A-Za-z_$][\w$]*"
JS_DATA_PREFIX = re.compile(
    rf"(?:export\s+default\s+|(?:(?:export\s+)?(?:const|let|var)\s+{IDENTIFIER}"
    rf"|module\.exports|(?:(?:window|globalThis)\.)?{IDENTIFIER})\s*=\s*)"
)


def ecef(lon, lat):
    sin_lat = math.sin(lat)
    radius = WGS84_A / math.sqrt(1 - WGS84_E2 * sin_lat * sin_lat)
    horizontal = radius * math.cos(lat)
    return horizontal * math.cos(lon), horizontal * math.sin(lon), radius * (1 - WGS84_E2) * sin_lat


ORIGIN = ecef(LON0, LAT0)


def projected(coordinate):
    lon, lat = coordinate[:2]
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Expected WGS 84 longitude and latitude in GeoJSON")
    x, y, z = (p - origin for p, origin in zip(ecef(math.radians(lon), math.radians(lat)), ORIGIN))
    east = -SIN_LON * x + COS_LON * y
    north = -SIN_LAT * (COS_LON * x + SIN_LON * y) + COS_LAT * z
    return east, north


def geojson_features(data):
    kind = data["type"]
    if kind == "FeatureCollection":
        return data["features"]
    if kind == "Feature":
        return [data]
    return [{"geometry": data, "properties": {}}]


def line_parts(geometry):
    if not geometry:
        return
    kind = geometry["type"]
    if kind == "LineString":
        yield geometry["coordinates"]
    elif kind == "MultiLineString":
        yield from geometry["coordinates"]
    elif kind == "GeometryCollection":
        for part in geometry["geometries"]:
            yield from line_parts(part)


def edges(geometry):
    for part in line_parts(geometry):
        projected_points = [projected(coordinate) for coordinate in part]
        for first, second in zip(projected_points, projected_points[1:]):
            if first != second:
                yield (first, second)


@dataclass(frozen=True)
class Segment:
    start: tuple
    end: tuple
    feature_id: str

    @property
    def bounds(self):
        x, y = self.start
        u, v = self.end
        return min(x, u), min(y, v), max(x, u), max(y, v)

    def distance_squared(self, x, y):
        a, b = self.start
        u, v = self.end
        dx, dy = u - a, v - b
        offset = ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy)
        offset = max(0, min(1, offset))
        return (x - a - offset * dx) ** 2 + (y - b - offset * dy) ** 2


@dataclass
class SpatialNode:
    bounds: tuple
    segments: list
    children: tuple = ()

    def distance_squared(self, x, y):
        left, bottom, right, top = self.bounds
        return max(left - x, x - right, 0) ** 2 + max(bottom - y, y - top, 0) ** 2


def build_index(segments):
    xs, ys, right, top = zip(*(segment.bounds for segment in segments))
    bounds = (min(xs), min(ys), max(right), max(top))
    if len(segments) <= 16:
        return SpatialNode(bounds, segments)
    axis = int(bounds[3] - bounds[1] > bounds[2] - bounds[0])
    segments.sort(key=lambda segment: segment.start[axis] + segment.end[axis])
    middle = len(segments) // 2
    return SpatialNode(bounds, [], (build_index(segments[:middle]), build_index(segments[middle:])))


def nearest(node, x, y, best=float("inf"), feature_id=""):
    if node.distance_squared(x, y) >= best:
        return best, feature_id
    if node.children:
        for child in sorted(node.children, key=lambda child: child.distance_squared(x, y)):
            best, feature_id = nearest(child, x, y, best, feature_id)
    else:
        for segment in node.segments:
            distance = segment.distance_squared(x, y)
            if distance < best:
                best, feature_id = distance, segment.feature_id
    return best, feature_id


def sample_route(route_edges, step_m):
    lengths = [math.dist(first, second) for first, second in route_edges]
    total = math.fsum(lengths)
    if not total:
        raise ValueError("No nonzero route lines in export")
    count = math.ceil(total / step_m)
    interval = total / count
    edge_index, cumulative = 0, 0.0
    samples = []
    for number in range(count):
        offset = (number + 0.5) * interval
        while offset >= cumulative + lengths[edge_index] and edge_index + 1 < len(lengths):
            cumulative += lengths[edge_index]
            edge_index += 1
        first, second = route_edges[edge_index]
        fraction = (offset - cumulative) / lengths[edge_index]
        samples.append(tuple(a + (b - a) * fraction for a, b in zip(first, second)))
    return total, samples


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_route(path):
    if path.suffix.casefold() != ".js":
        return read_json(path)
    source = path.read_text(encoding="utf-8-sig").strip()
    match = JS_DATA_PREFIX.match(source)
    if match:
        source = source[match.end():]
    try:
        return json.loads(source.removesuffix(";").rstrip())
    except json.JSONDecodeError as error:
        raise ValueError(
            ".js file must contain GeoJSON or a single assignment or export of a GeoJSON object"
        ) from error


def nps_network(path):
    data = read_json(path)
    segments, names = [], {}
    for number, feature in enumerate(geojson_features(data), 1):
        attributes = feature.get("properties") or {}
        key = str(attributes.get("OBJECTID", feature.get("id", number)))
        names[key] = attributes.get("TRLNAME") or attributes.get("MAPLABEL") or ""
        segments.extend(Segment(a, b, key) for a, b in edges(feature.get("geometry")))
    if not segments:
        raise ValueError("NPS file contains no trail lines")
    return build_index(segments), names, data.get("retrieved_utc", ""), data.get("source_layer", "")


def percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def published_alltrails(path):
    if not path:
        return {}
    required = tuple(field for field in ALLTRAILS_FIELDS if field != "review_count")
    rows = read_csv(path, required, ("trail_url",), ("review_count", "activities_count"))
    result = {}
    for row in rows.values():
        route_id, _ = alltrails_route(row["trail_url"], row["route_name"])
        filename = normalized_name(route_id.rsplit("/", 1)[-1])
        if filename in result:
            raise ValueError(f"Duplicate listing slug: {filename}")
        result[filename] = row
    return result


def published_nps(path):
    if not path:
        return {}
    rows = read_csv(path, REFERENCE_FIELDS, ("route_file",))
    results = {}
    for row in rows.values():
        key = normalized_name(Path(row["route_file"]).stem)
        if key in results:
            raise ValueError(f"Duplicate reference route filename: {row['route_file']}")
        status = row["match_status"]
        if status not in {"pending", "approved", "rejected"}:
            raise ValueError(f"{key}: use pending, approved, or rejected")
        if status == "approved" and (not row["nps_url"] or not row["match_notes"]):
            raise ValueError(f"{key}: approved NPS matches require a source URL and match notes")
        results[key] = row
    return results


def review_metrics(row, platform, reference):
    row.update({
        "route_name": platform.get("route_name"), "alltrails_url": platform.get("trail_url"),
        "alltrails_observed_date": platform.get("observed_date"),
        "review_count": platform.get("review_count"),
        "activities_count": platform.get("activities_count"),
        "nps_route_match": reference.get("match_status", "missing"),
        "nps_hike_url": reference.get("nps_url"), "match_notes": reference.get("match_notes"),
    })
    fields = (
        ("distance", "distance_mi", "nps_distance_mi", "mi"),
        ("gain", "elevation_gain_ft", "nps_gain_ft", "ft"),
    )
    for name, alltrails_field, nps_field, unit in fields:
        alltrails = platform.get(alltrails_field, "").replace(",", "")
        official = reference.get(nps_field, "").replace(",", "")
        a = to_meters(alltrails, unit, f"{row['route_file']} AllTrails {name}")
        b = to_meters(official, unit, f"{row['route_file']} NPS {name}")
        row[f"alltrails_{name}_{unit}"] = alltrails
        row[f"nps_{name}_{unit}"] = official
        if (row["geometry_status"] == "ok" and row["nps_route_match"] == "approved"
                and a is not None and b is not None):
            difference = (a - b) / to_meters("1", unit, unit)
            row[f"{name}_difference_{unit}"] = round(difference, 6)
            row[f"{name}_absolute_difference_{unit}"] = round(abs(difference), 6)


GEOMETRY_FIELDS = (
    "route_file", "route_name", "geometry_status", "geometry_note", "export_length_2d_m",
    "sample_count", "median_to_nps_m", "p95_to_nps_m",
    *(f"pct_within_{distance}m" for distance in THRESHOLDS),
)
MEASUREMENT_FIELDS = (
    "alltrails_url", "alltrails_observed_date", "review_count", "activities_count", "nps_route_match",
    "nps_hike_url", "match_notes", "alltrails_distance_mi", "nps_distance_mi",
    "distance_difference_mi", "distance_absolute_difference_mi", "alltrails_gain_ft",
    "nps_gain_ft", "gain_difference_ft", "gain_absolute_difference_ft",
)
CANDIDATE_FIELDS = ("route_file", "nps_object_id", "nps_trail_name", "sample_points_within_50m")


def geometry_comparison(path, index, names, step_m):
    data = read_route(path)
    route_edges = [
        edge
        for feature in geojson_features(data)
        for edge in edges(feature.get("geometry"))
    ]
    length, samples = sample_route(route_edges, step_m)
    distances, candidates = [], Counter()
    for x, y in samples:
        distance_squared, key = nearest(index, x, y)
        if distance_squared <= 50 ** 2:
            candidates[key] += 1
        distances.append(math.sqrt(distance_squared))
    row = {
        "geometry_status": "ok", "export_length_2d_m": round(length, 2),
        "sample_count": len(samples), "median_to_nps_m": round(statistics.median(distances), 2),
        "p95_to_nps_m": round(percentile(distances, 0.95), 2),
    }
    for tolerance in THRESHOLDS:
        row[f"pct_within_{tolerance}m"] = round(
            100 * sum(distance <= tolerance for distance in distances) / len(distances), 2
        )
    matches = [
        dict(zip(CANDIDATE_FIELDS, (path.name, key, names[key], count)))
        for key, count in candidates.most_common()
    ]
    return row, matches


def summary_text(rows, step_m, nps_source, retrieved):
    usable = [row for row in rows if row["geometry_status"] == "ok"]
    lines = [
        "# Shenandoah trail comparison", "",
        f"- Route exports processed … {len(rows)}",
        f"- Route exports with usable line geometry … {len(usable)}",
        f"- Route exports with geometry errors … {len(rows) - len(usable)}",
        f"- Maximum along-route spacing between analysis samples … {step_m:g} m",
    ]
    if nps_source:
        lines.append(f"- NPS line dataset … {nps_source}")
    if retrieved:
        lines.append(f"- NPS line snapshot time (UTC) … {retrieved}")
    if usable:
        lines.extend(["", "## Route alignment", ""])
        for tolerance in THRESHOLDS:
            values = [row[f"pct_within_{tolerance}m"] for row in usable]
            lines.append(
                f"- Within {tolerance} m of an NPS line … median {statistics.median(values):.1f}% "
                f"across hikes (range {min(values):.1f}% to {max(values):.1f}%)"
            )
        offsets = [row["median_to_nps_m"] for row in usable]
        lines.append(f"- Median of the hike-level median offsets … {statistics.median(offsets):.1f} m")
    lines.extend(["", "## Published measurements for approved route matches", ""])
    for name, unit in (("distance", "mi"), ("gain", "ft")):
        field = f"{name}_difference_{unit}"
        differences = [row[field] for row in rows if field in row]
        if differences:
            lines.append(
                f"- {name.capitalize()} … {len(differences)} pairs, "
                f"median absolute difference {statistics.median(map(abs, differences)):.3g} {unit}, "
                f"median signed difference {statistics.median(differences):+.3g} {unit}. "
                f"Above NPS {sum(d > 0 for d in differences)}, below NPS "
                f"{sum(d < 0 for d in differences)}, tied {sum(d == 0 for d in differences)}."
            )
        else:
            lines.append(f"- {name.capitalize()} … no approved pairs with both published values.")
    lines.extend([
        "", "## Interpretation", "",
        "Proximity describes agreement with the nearest mapped NPS trail line. It can include "
        "parallel or crossing trails and does not establish an identical hike or ground accuracy. "
        "Check route variants and connector segments before approving measurement pairs.",
        "",
        "Signed differences are AllTrails minus NPS. Published distance and gain differences can "
        "reflect route and measurement conventions. Hikes, rather than individual sampled "
        "points, are the units in the sample summaries. No GPS contribution effect is estimated.",
        "",
    ])
    return "\n".join(lines)


def run(args):
    routes = sorted(
        (path for path in args.routes.iterdir()
         if path.is_file() and path.suffix.casefold() in ROUTE_SUFFIXES),
        key=lambda path: path.name.casefold(),
    )
    if not routes:
        raise ValueError(f"No .geojson, .json, or .js route exports in {args.routes}")
    if args.nps.resolve() in {path.resolve() for path in routes}:
        raise ValueError("Keep the NPS inventory outside the AllTrails route folder")
    if len({normalized_name(path.stem) for path in routes}) != len(routes):
        raise ValueError("Route exports need distinct names. Keep one file per hike.")
    files = ("route_comparison.csv", "nearest_nps_segments.csv", "summary.md",
             "nps_reference_review.csv")
    for name in files:
        if (args.output / name).exists():
            raise ValueError(f"{args.output / name} already exists. Choose a new output folder.")
    crowd, reference = published_alltrails(args.alltrails), published_nps(args.references)
    crowd_keys_by_name = defaultdict(list)
    for key, row in crowd.items():
        crowd_keys_by_name[normalized_name(row["route_name"])].append(key)
    index, names, retrieved, source = nps_network(args.nps)
    rows, candidates, review_rows = [], [], []
    used_crowd, used_reference = set(), set()
    for path in routes:
        row = {"route_file": path.name}
        try:
            result, matches = geometry_comparison(path, index, names, args.spacing)
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as error:
            row.update(geometry_status="invalid", geometry_note=str(error))
        else:
            row.update(result)
            candidates.extend(matches)
        key = normalized_name(path.stem)
        name_keys = crowd_keys_by_name.get(key, [])
        crowd_key = key if key in crowd or len(name_keys) != 1 else name_keys[0]
        ref_key = key if key in reference else crowd_key
        if crowd_key in crowd and crowd_key in used_crowd:
            raise ValueError(f"More than one export matches {crowd[crowd_key]['route_name']}. "
                             "Keep one file per hike.")
        if ref_key in reference and ref_key in used_reference:
            raise ValueError(f"More than one export matches reference {reference[ref_key]['route_file']}. "
                             "Keep one file per hike.")
        official = reference.get(ref_key, {})
        review_metrics(row, crowd.get(crowd_key, {}), official)
        used_crowd.add(crowd_key)
        used_reference.add(ref_key)
        review_rows.append({"match_status": "pending", **official, "route_file": path.name})
        rows.append(row)

    unmatched = (crowd.keys() - used_crowd) | (reference.keys() - used_reference)
    if unmatched:
        print("Input table rows without a corresponding export:", ", ".join(sorted(unmatched)))
    args.output.mkdir(parents=True, exist_ok=True)
    write_csv(args.output / files[0], (*GEOMETRY_FIELDS, *MEASUREMENT_FIELDS), rows)
    write_csv(args.output / files[1], CANDIDATE_FIELDS, candidates)
    with (args.output / files[2]).open("x", encoding="utf-8") as stream:
        stream.write(summary_text(rows, args.spacing, source, retrieved))
    write_csv(args.output / files[3], REFERENCE_FIELDS, review_rows)
    print(f"Analyzed {len(rows)} route files. Open {args.output / files[2]}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routes", type=Path, required=True, help="folder of AllTrails .geojson, .json, or .js tracks")
    parser.add_argument("--nps", type=Path, default=HERE / "nps_shenandoah.geojson")
    parser.add_argument("--alltrails", type=Path, help="optional existing alltrails-entry.csv")
    parser.add_argument("--references", type=Path, help="optional reviewed NPS hike measurements CSV")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--spacing", type=float, default=DEFAULT_STEP_M, help="maximum sampling interval in meters")
    args = parser.parse_args()
    if not math.isfinite(args.spacing) or not 1 <= args.spacing <= 100:
        parser.error("--spacing must be between 1 and 100 meters")
    try:
        run(args)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
