"""ingest_elevation: Copernicus DEM GLO-90 (public on AWS Open Data) -> mean elevation per 9 km cell.

Fast path for the elevation while the AppEEARS SRTM task is queued. Source: ESA Copernicus DEM GLO-90
(not NASA), 3 arc-second (~90 m), EPSG:4326, 1 x 1 degree COG tiles, no account needed.
Event (optional): {"zones": ["coah-norte"], "force": true}
Output:
  raw/elevation/ingest_date=YYYY-MM-DD/tiles/{tile}.tif        tiles as-is
  raw/elevation/ingest_date=YYYY-MM-DD/cell_elevation.parquet  one row per cell
  raw/elevation/ingest_date=YYYY-MM-DD/request.json
"""
from __future__ import annotations

import io
import math

import numpy as np
import pandas as pd
import rasterio
import requests
from pyproj import Transformer

from ingest.common import grid, s3io
from ingest.common.cells import load_cells

BASE = "https://copernicus-dem-90m.s3.amazonaws.com"
SOURCE_ID = "copernicus_dem_glo90"
_ll_to_ease = Transformer.from_crs(4326, 6933, always_xy=True)


def tile_name(lat_floor: int, lon_floor: int) -> str:
    ns = "N" if lat_floor >= 0 else "S"
    ew = "E" if lon_floor >= 0 else "W"
    return f"Copernicus_DSM_COG_30_{ns}{abs(lat_floor):02d}_00_{ew}{abs(lon_floor):03d}_00_DEM"


def tiles_for_cells(cells: list[dict]) -> list[tuple[int, int]]:
    """1-degree tiles (lat_floor, lon_floor) touched by the cell polygons."""
    tiles = set()
    for c in cells:
        ring = grid.cell_polygon(c["row"], c["col"])
        lons, lats = [p[0] for p in ring], [p[1] for p in ring]
        for la in range(math.floor(min(lats)), math.floor(max(lats)) + 1):
            for lo in range(math.floor(min(lons)), math.floor(max(lons)) + 1):
                tiles.add((la, lo))
    return sorted(tiles)


def pixel_cells(transform, shape: tuple[int, int]) -> np.ndarray:
    """EASE-2 9 km code (row * N_COLS + col) of every pixel center of a lon/lat raster."""
    rows, cols = np.indices(shape)
    lons = transform.c + (cols + 0.5) * transform.a
    lats = transform.f + (rows + 0.5) * transform.e
    ex, ey = _ll_to_ease.transform(lons.ravel(), lats.ravel())
    erow = np.floor((grid.Y0 - np.asarray(ey)) / grid.RES_M).astype(np.int64)
    ecol = np.floor((np.asarray(ex) - grid.X0) / grid.RES_M).astype(np.int64)
    return (erow * grid.N_COLS + ecol).reshape(shape)


def cell_sums(values: np.ndarray, codes: np.ndarray, wanted: set[int]) -> pd.DataFrame:
    """Partial sums per cell for one tile (a cell can span two tiles; they are combined later)."""
    df = pd.DataFrame({"code": codes.ravel(), "v": values.ravel().astype("float64")})
    df = df[df["code"].isin(wanted) & np.isfinite(df["v"])]
    df["v2"] = df["v"] ** 2
    return df.groupby("code").agg(n=("v", "size"), s=("v", "sum"), s2=("v2", "sum"),
                                  vmin=("v", "min"), vmax=("v", "max")).reset_index()


def combine(parts: list[pd.DataFrame]) -> pd.DataFrame:
    g = pd.concat(parts, ignore_index=True).groupby("code").agg(
        n=("n", "sum"), s=("s", "sum"), s2=("s2", "sum"), vmin=("vmin", "min"), vmax=("vmax", "max"))
    mean = g["s"] / g["n"]
    return pd.DataFrame({
        "elev_mean_m": mean, "elev_std_m": np.sqrt(np.maximum(g["s2"] / g["n"] - mean**2, 0.0)),
        "elev_min_m": g["vmin"], "elev_max_m": g["vmax"], "n_pixels": g["n"].astype("int64"),
    })


def handler(event=None, context=None):
    event = event or {}
    if not event.get("force") and any(
        k.endswith("/cell_elevation.parquet") for k in s3io.list_keys("raw/elevation/ingest_date=")
    ):
        return {"cached": True}
    cells = load_cells(event.get("zones"))
    wanted = {c["row"] * grid.N_COLS + c["col"]: c for c in cells}
    prefix = f"raw/elevation/ingest_date={s3io.today()}"
    parts, urls = [], []
    for lat_floor, lon_floor in tiles_for_cells(cells):
        name = tile_name(lat_floor, lon_floor)
        url = f"{BASE}/{name}/{name}.tif"
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        s3io.put_bytes(f"{prefix}/tiles/{name}.tif", r.content, "image/tiff")
        urls.append(url)
        with rasterio.open(io.BytesIO(r.content)) as ds:
            arr = ds.read(1).astype("float64")
            if ds.nodata is not None:
                arr[arr == ds.nodata] = np.nan
            parts.append(cell_sums(arr, pixel_cells(ds.transform, arr.shape), set(wanted)))

    stats = combine(parts).reindex(list(wanted))
    if stats["elev_mean_m"].isna().any():
        raise RuntimeError(f"{int(stats['elev_mean_m'].isna().sum())} cells without DEM pixels")
    stats.insert(0, "zone_id", [wanted[c]["zone_id"] for c in stats.index])
    stats.insert(1, "cell_id", [wanted[c]["cell_id"] for c in stats.index])
    stats["source_id"] = SOURCE_ID
    buf = io.BytesIO()
    stats.reset_index(drop=True).to_parquet(buf, index=False)
    s3io.put_bytes(f"{prefix}/cell_elevation.parquet", buf.getvalue())
    s3io.put_json(f"{prefix}/request.json", {"source": SOURCE_ID, "urls": urls})
    return {"cells": len(stats), "tiles": len(urls), "min_pixels": int(stats["n_pixels"].min()),
            "elev_min_m": round(float(stats["elev_mean_m"].min())), "elev_max_m": round(float(stats["elev_mean_m"].max()))}
