"""ingest_elevation: Copernicus DEM GLO-90 (public on AWS Open Data) -> elevation and terrain per 9 km cell.

Source: ESA Copernicus DEM GLO-90 (not NASA), 3 arc-second (~90 m), EPSG:4326, 1 x 1 degree COG tiles, no
account needed. Work is split in 1-degree blocks (ingest/common/blocks.py; each cell in exactly one block):
  {"block": "N25_W102"}                    downloads the tiles of the block that are not yet in raw (any
                                           ingest_date) and writes cell_elevation_{block}.parquet (+ "force")
  {"block": "N25_W102", "terrain": true}   reads the tiles from raw (no download), builds one mosaic around the
                                           block (so slope and the 1 km window are not cut at tile edges) and
                                           writes cell_terrain_{block}.parquet: elevation stats, slope mean/P90,
                                           dominant aspect and cold-air pooling share (estimate), per cell
Output:
  raw/elevation/ingest_date=YYYY-MM-DD/tiles/{tile}.tif                 tiles as-is
  raw/elevation/ingest_date=YYYY-MM-DD/cell_elevation_{block}.parquet   one row per cell of the block
  raw/elevation/ingest_date=YYYY-MM-DD/cell_terrain_{block}.parquet
  (+ .request.json next to each). The older cell_elevation.parquet / cell_terrain.parquet (per zone run) are
  ignored by silver.
"""
from __future__ import annotations

import io
import math

import numpy as np
import pandas as pd
import rasterio
import requests
import yaml
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.merge import merge

from ingest.common import grid, s3io, terrain
from ingest.common.blocks import cells_bbox, cells_of_block
from ingest.common.cells import CELLS_CSV, load_cells

BASE = "https://copernicus-dem-90m.s3.amazonaws.com"
SOURCE_ID = "copernicus_dem_glo90"
_ll_to_ease = Transformer.from_crs(4326, 6933, always_xy=True)
THRESHOLDS_YAML = CELLS_CSV.parents[1] / "config" / "thresholds.yaml"
MOSAIC_PAD_DEG = 0.02   # > half of the 1 km cold-pool window, so edge cells see their whole neighborhood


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


def snap_bounds(bounds, transform) -> tuple[float, float, float, float]:
    """Expands bounds to the pixel grid of the tiles, so merge() never resamples."""
    a, e, c, f = transform.a, transform.e, transform.c, transform.f
    left = c + math.floor((bounds[0] - c) / a) * a
    right = c + math.ceil((bounds[2] - c) / a) * a
    top = f + math.floor((bounds[3] - f) / e) * e
    bottom = f + math.ceil((bounds[1] - f) / e) * e
    return left, bottom, right, top


def block_terrain(tile_bytes: list[bytes], cells: list[dict], params: dict) -> pd.DataFrame:
    """Pixel table (code, elev, slope_pct, sector, cold_pool) of one block's cells from its tile mosaic."""
    files = [MemoryFile(b) for b in tile_bytes]
    datasets = [f.open() for f in files]
    try:
        bounds = snap_bounds(cells_bbox(cells, MOSAIC_PAD_DEG), datasets[0].transform)
        mosaic, transform = merge(datasets, bounds=bounds, nodata=-32767.0, dtype="float64")
    finally:
        for d in datasets:
            d.close()
        for f in files:
            f.close()
    dem = mosaic[0]
    dem[dem == -32767.0] = np.nan
    row_lat = transform.f + (np.arange(dem.shape[0]) + 0.5) * transform.e
    px = terrain.terrain_pixels(dem, abs(transform.e), row_lat, params)
    codes = pixel_cells(transform, dem.shape)
    wanted = {c["row"] * grid.N_COLS + c["col"] for c in cells}
    mask = np.isin(codes, list(wanted))
    return pd.DataFrame({"code": codes[mask], "elev": dem[mask], "slope_pct": px["slope_pct"][mask],
                         "sector": px["sector"][mask], "cold_pool": px["cold_pool"][mask]})


def tile_index() -> dict[str, str]:
    """{tile name: key} of the DEM tiles already in raw, keeping the latest ingest_date of each tile."""
    keys = sorted(k for k in s3io.list_keys("raw/elevation/ingest_date=") if "/tiles/" in k and k.endswith(".tif"))
    return {k.rsplit("/", 1)[-1][:-4]: k for k in keys}


def mosaic_tiles(cells: list[dict]) -> list[tuple[int, int]]:
    """Tiles (lat_floor, lon_floor) needed for the padded mosaic around a set of cells."""
    lon0, lat0, lon1, lat1 = cells_bbox(cells, MOSAIC_PAD_DEG)
    return [(la, lo) for la in range(math.floor(lat0), math.floor(lat1) + 1)
            for lo in range(math.floor(lon0), math.floor(lon1) + 1)]


def put_parquet(key: str, df: pd.DataFrame) -> None:
    buf = io.BytesIO()
    df.reset_index(drop=True).to_parquet(buf, index=False)
    s3io.put_bytes(key, buf.getvalue())


def existing(name: str) -> bool:
    return any(k.endswith("/" + name) for k in s3io.list_keys("raw/elevation/ingest_date="))


def terrain_handler(event: dict) -> dict:
    block = event["block"]
    params = yaml.safe_load(THRESHOLDS_YAML.read_text())["terrain"]
    out_name = f"cell_terrain_{block}.parquet"
    if not event.get("force") and existing(out_name):
        return {"block": block, "cached": True}
    cells = cells_of_block(load_cells(), block)
    tiles = tile_index()
    names = sorted(n for n in (tile_name(*t) for t in mosaic_tiles(cells)) if n in tiles)  # missing = no land
    if not names:
        raise RuntimeError(f"no DEM tiles in raw for block {block}; run ingest_elevation {{'block': ...}} first")
    px = block_terrain([s3io.get_bytes(tiles[n]) for n in names], cells, params)

    wanted = {c["row"] * grid.N_COLS + c["col"]: c for c in cells}
    stats = terrain.aggregate_terrain(px).reindex(list(wanted))
    if stats["elev_mean_m"].isna().any():
        raise RuntimeError(f"{int(stats['elev_mean_m'].isna().sum())} cells without DEM pixels in {block}")
    stats.insert(0, "zone_id", [wanted[c]["zone_id"] for c in stats.index])
    stats.insert(1, "cell_id", [wanted[c]["cell_id"] for c in stats.index])
    stats["source_id"] = SOURCE_ID
    prefix = f"raw/elevation/ingest_date={s3io.today()}"
    put_parquet(f"{prefix}/{out_name}", stats)
    s3io.put_json(f"{prefix}/cell_terrain_{block}.request.json",
                  {"source": SOURCE_ID, "params": params, "tiles": [tiles[n] for n in names]})
    return {"block": block, "cells": len(stats),
            "slope_mean_pct": [round(float(stats["slope_mean_pct"].min()), 1),
                               round(float(stats["slope_mean_pct"].max()), 1)],
            "cold_pool_share_max": round(float(stats["cold_air_pooling_share"].max()), 3)}


def handler(event=None, context=None):
    event = event or {}
    if "block" not in event:
        raise ValueError('event needs {"block": "N25_W102"} (python -m ingest.common.blocks lists them)')
    if event.get("terrain"):
        return terrain_handler(event)
    block = event["block"]
    out_name = f"cell_elevation_{block}.parquet"
    if not event.get("force") and existing(out_name):
        return {"block": block, "cached": True}
    cells = cells_of_block(load_cells(), block)
    wanted = {c["row"] * grid.N_COLS + c["col"]: c for c in cells}
    tiles = tile_index()
    prefix = f"raw/elevation/ingest_date={s3io.today()}"
    # tiles of the padded mosaic too, so the terrain mode of this block finds everything in raw. Sorted as
    # (lat, lon) tuples like the first per-zone run: same summation order -> bit-identical cell means.
    needed = sorted(set(mosaic_tiles(cells)) | set(tiles_for_cells(cells)))
    parts, urls, downloaded = [], [], []
    for name in (tile_name(la, lo) for la, lo in needed):
        if name in tiles:
            body = s3io.get_bytes(tiles[name])
        else:
            url = f"{BASE}/{name}/{name}.tif"
            r = requests.get(url, timeout=120)
            if r.status_code in (403, 404):   # no tile = no land in that degree (only possible in the pad)
                continue
            r.raise_for_status()
            body = r.content
            s3io.put_bytes(f"{prefix}/tiles/{name}.tif", body, "image/tiff")
            downloaded.append(name)
        urls.append(f"{BASE}/{name}/{name}.tif")
        with rasterio.open(io.BytesIO(body)) as ds:
            arr = ds.read(1).astype("float64")
            if ds.nodata is not None:
                arr[arr == ds.nodata] = np.nan
            parts.append(cell_sums(arr, pixel_cells(ds.transform, arr.shape), set(wanted)))

    stats = combine(parts).reindex(list(wanted))
    if stats["elev_mean_m"].isna().any():
        raise RuntimeError(f"{int(stats['elev_mean_m'].isna().sum())} cells without DEM pixels in {block}")
    stats.insert(0, "zone_id", [wanted[c]["zone_id"] for c in stats.index])
    stats.insert(1, "cell_id", [wanted[c]["cell_id"] for c in stats.index])
    stats["source_id"] = SOURCE_ID
    put_parquet(f"{prefix}/{out_name}", stats)
    s3io.put_json(f"{prefix}/cell_elevation_{block}.request.json", {"source": SOURCE_ID, "urls": urls})
    return {"block": block, "cells": len(stats), "tiles": len(urls), "downloaded": downloaded,
            "min_pixels": int(stats["n_pixels"].min()),
            "elev_min_m": round(float(stats["elev_mean_m"].min())),
            "elev_max_m": round(float(stats["elev_mean_m"].max()))}
