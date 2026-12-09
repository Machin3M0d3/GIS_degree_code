#!/usr/bin/env python3
"""Sample USGS 3DEP terrain slope along the routes approved for comparison."""

import argparse
import csv
import math
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from compare_trail_geometry import geojson_features, line_parts, projected, read_route
from run_shenandoah import read_rows, stage_routes

TILE_URL = (
    "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/"
    "TIFF/current/n39w079/USGS_13_n39w079.tif"
)
GRID = 10800
SPACING = 30.0


def route_points(path):
    parts = [part for feature in geojson_features(read_route(path))
             for part in line_parts(feature.get("geometry"))]
    segments = [(a, b, math.dist(projected(a), projected(b)))
                for part in parts for a, b in zip(part, part[1:])]
    segments = [(a, b, distance) for a, b, distance in segments if distance]
    length = math.fsum(distance for _, _, distance in segments)
    if not length:
        raise ValueError(f"{path.name}: no route length")
    count = math.ceil(length / SPACING)
    interval = length / count
    index, left = 0, 0.0
    for i in range(count):
        along = (i + 0.5) * interval
        while left + segments[index][2] <= along:
            left += segments[index][2]
            index += 1
        a, b, distance = segments[index]
        fraction = (along - left) / distance
        yield along, a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction


def export_dem(points, source):
    _, lons, lats = zip(*points)
    west, east = min(lons) - 4 / GRID, max(lons) + 4 / GRID
    south, north = min(lats) - 4 / GRID, max(lats) + 4 / GRID
    if not (-79 <= west < east <= -78 and 38 <= south < north <= 39):
        raise ValueError("Route lies outside the fixed USGS tile n39w079")

    with TemporaryDirectory() as temp:
        destination = Path(temp) / "dem.tif"
        environment = {**os.environ, "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
                       "GDAL_HTTP_TIMEOUT": "18", "GDAL_HTTP_MAX_RETRY": "2"}
        command = [
            "gdal_translate", "-q", "-projwin", str(west), str(north), str(east), str(south),
            "-co", "COMPRESS=DEFLATE", source, str(destination),
        ]
        response = subprocess.run(command, env=environment, capture_output=True, text=True, timeout=90)
        if response.returncode:
            raise ValueError(response.stderr.strip() or "GDAL failed to crop the USGS DEM")
        raw = destination.read_bytes()
    image = Image.open(BytesIO(raw))
    pixels = image.tag_v2.get(33550, ())
    if (image.mode != "F" or len(pixels) != 3
            or not all(math.isclose(value, 1 / GRID, rel_tol=1e-6) for value in pixels[:2])):
        raise ValueError("Expected the native 1/3-arc-second float grid")
    return image, sha256(raw).hexdigest()


def terrain_slope(image, lon, lat):
    sx, sy, _ = image.tag_v2[33550]
    i, j, _, x, y, _ = image.tag_v2[33922][:6]
    col, row = math.floor(i + (lon - x) / sx), math.floor(j + (y - lat) / sy)
    if not (0 < col < image.width - 1 and 0 < row < image.height - 1):
        return None
    heights = [image.getpixel((col + dx, row + dy))
               for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
    if any(not -500 < h < 5000 for h in heights):
        return None
    a, b, c, d, _, f, g, h, k = heights
    dx_m = math.dist(projected((lon, lat)), projected((lon + sx, lat)))
    dy_m = math.dist(projected((lon, lat)), projected((lon, lat + sy)))
    dx = ((c + 2*f + k) - (a + 2*d + g)) / (8 * dx_m)
    dy = ((g + 2*h + k) - (a + 2*b + c)) / (8 * dy_m)
    return math.degrees(math.atan(math.hypot(dx, dy)))


def sample_one(path, source):
    points = list(route_points(path))
    image, checksum = export_dem(points, source)
    with image:
        rows = [
            {"route_file": path.name, "along_m": round(along, 3), "longitude": round(lon, 8),
             "latitude": round(lat, 8), "slope_degrees": terrain_slope(image, lon, lat)}
            for along, lon, lat in points
        ]
    return rows, {
        "route_file": path.name, "usgs_tile": "n39w079", "source": source.removeprefix("/vsicurl/"),
        "route_sha256": sha256(path.read_bytes()).hexdigest(),
        "tiff_sha256": checksum, "retrieved_utc": datetime.now(timezone.utc).isoformat(),
    }


def save(path, rows):
    with path.open("x", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routes", required=True, type=Path, help="AllTrails export directory or ZIP")
    parser.add_argument("--references", required=True, type=Path, help="original reviewed route-pair CSV")
    parser.add_argument("--dem", type=Path, help="local copy of USGS_13_n39w079.tif")
    parser.add_argument("--output", required=True, type=Path, help="new cache folder")
    args = parser.parse_args()
    try:
        if args.output.exists():
            raise ValueError("Choose a new output folder")
        source = str(args.dem.resolve()) if args.dem else "/vsicurl/" + TILE_URL
        references = [row for row in read_rows(args.references) if row["match_status"] == "approved"]
        with TemporaryDirectory() as temp:
            stage = Path(temp) / "routes"
            stage_routes(args.routes, references, stage)
            with ThreadPoolExecutor(max_workers=3) as pool:
                downloads = list(pool.map(lambda path: sample_one(path, source), sorted(stage.iterdir())))
        args.output.mkdir(parents=True, exist_ok=False)
        save(args.output / "terrain-slope-samples.csv", [r for block, _ in downloads for r in block])
        save(args.output / "terrain-source-log.csv", [metadata for _, metadata in downloads])
        print(f"Sampled {len(downloads)} route profiles from USGS tile n39w079.")
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
