"""EASE-Grid 2.0 global 9 km (the SMAP L4 grid): cell ids, centroids, cells per bbox.

Constants from NSIDC "A Guide to EASE Grids" (EPSG:6933, 3856 x 1624 cells).
"""
from __future__ import annotations

import math

from pyproj import Transformer

RES_M = 9008.055210146
X0 = -17367530.44516138  # upper-left corner
Y0 = 7314540.830638
N_COLS = 3856
N_ROWS = 1624
LEVEL = "cell_9km"

_to_ease = Transformer.from_crs(4326, 6933, always_xy=True)
_to_ll = Transformer.from_crs(6933, 4326, always_xy=True)


def cell_id(row: int, col: int) -> str:
    return f"E9_r{row:04d}_c{col:04d}"


def cell_of(lon: float, lat: float) -> tuple[int, int]:
    """(row, col) of the cell containing a WGS84 point."""
    x, y = _to_ease.transform(lon, lat)
    row = math.floor((Y0 - y) / RES_M)
    col = math.floor((x - X0) / RES_M)
    if not (0 <= row < N_ROWS and 0 <= col < N_COLS):
        raise ValueError(f"point ({lon}, {lat}) is outside the EASE-2 9 km grid")
    return row, col


def cell_center(row: int, col: int) -> tuple[float, float]:
    """(lon, lat) of the cell centroid."""
    return _to_ll.transform(X0 + (col + 0.5) * RES_M, Y0 - (row + 0.5) * RES_M)


def cell_polygon(row: int, col: int) -> list[tuple[float, float]]:
    """Closed ring of (lon, lat) corners."""
    xs = (X0 + col * RES_M, X0 + (col + 1) * RES_M)
    ys = (Y0 - row * RES_M, Y0 - (row + 1) * RES_M)
    ring = [(xs[0], ys[0]), (xs[1], ys[0]), (xs[1], ys[1]), (xs[0], ys[1]), (xs[0], ys[0])]
    return [_to_ll.transform(x, y) for x, y in ring]


def cell_wkt(row: int, col: int) -> str:
    pts = ", ".join(f"{lon:.6f} {lat:.6f}" for lon, lat in cell_polygon(row, col))
    return f"POLYGON(({pts}))"


def cells_in_bbox(lon_min: float, lat_min: float, lon_max: float, lat_max: float) -> list[dict]:
    """Cells whose centroid falls inside the bbox."""
    r0, c0 = cell_of(lon_min, lat_max)
    r1, c1 = cell_of(lon_max, lat_min)
    out = []
    for row in range(r0, r1 + 1):
        for col in range(c0, c1 + 1):
            lon, lat = cell_center(row, col)
            if lon_min <= lon <= lon_max and lat_min <= lat <= lat_max:
                out.append(
                    {
                        "cell_id": cell_id(row, col),
                        "row": row,
                        "col": col,
                        "lat": round(lat, 6),
                        "lon": round(lon, 6),
                        "geometry_wkt": cell_wkt(row, col),
                        "level": LEVEL,
                        "resolution_m": round(RES_M),
                    }
                )
    return out


def _bbox_distance(lon: float, lat: float, bbox: list[float]) -> float:
    """Euclidean distance in degrees from a point to a lon/lat rectangle (0 if inside). Used only to break ties."""
    lon_min, lat_min, lon_max, lat_max = bbox
    return math.hypot(max(lon_min - lon, 0, lon - lon_max), max(lat_min - lat, 0, lat - lat_max))


def assign_zone(lon: float, lat: float, zones: list[dict]) -> str:
    """One zone per point: the first zone whose bbox contains it (half-open [min, max)); otherwise the nearest."""
    for z in zones:
        lon_min, lat_min, lon_max, lat_max = z["bbox"]
        if lon_min <= lon < lon_max and lat_min <= lat < lat_max:
            return z["zone_id"]
    return min(zones, key=lambda z: _bbox_distance(lon, lat, z["bbox"]))["zone_id"]


def cells_for_config(config: dict) -> list[dict]:
    """All cells covering config["state"]["bbox"] (centroid inside), each assigned to exactly one zone."""
    zones = config["zones"]
    return [
        {"zone_id": assign_zone(c["lon"], c["lat"], zones), **c}
        for c in cells_in_bbox(*config["state"]["bbox"])
    ]
