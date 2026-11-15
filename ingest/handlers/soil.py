"""ingest_soil: SoilGrids 2.0 WCS -> raw/soil/ (GeoTIFF as-is + zonal table per 9 km cell).

One invocation per (1-degree block, variable): {"block": "N25_W102", "variable": "clay"}  (+ "force": true)
Blocks: ingest/common/blocks.py (each cell in exactly one block; `python -m ingest.common.blocks` lists them).
Output (values in SoilGrids native integer units; conversion happens in silver):
  raw/soil/ingest_date=YYYY-MM-DD/block={block}/{coverage}.tif          9 files (3 depths x 3 stats)
  raw/soil/ingest_date=YYYY-MM-DD/block={block}/{variable}.request.json
  raw/soil_zonal/ingest_date=YYYY-MM-DD/{block}_{variable}.parquet       (zone_id column per cell)
The older per-zone files ({zone_id}_{variable}.parquet) are ignored by silver.
Verified on 2026-11-14: native subset returns ~250 m pixels, int16, nodata not declared and 0 = masked.
"""
from __future__ import annotations

import io
import time

import numpy as np
import pandas as pd
import rasterio
import requests
from pyproj import Transformer

from ingest.common import grid, s3io
from ingest.common.blocks import cells_bbox, cells_of_block
from ingest.common.cells import load_cells

WCS = "https://maps.isric.org/mapserv"
CRS_URI = "http://www.opengis.net/def/crs/EPSG/0/152160"
IGH = "+proj=igh +lon_0=0 +datum=WGS84 +units=m +no_defs"
VARIABLES = ["clay", "sand", "silt", "soc", "nitrogen", "cec", "phh2o", "bdod", "wv0033", "wv1500"]
DEPTHS = ["0-5cm", "5-15cm", "15-30cm"]
STATS = ["mean", "Q0.05", "Q0.95"]
PAD_DEG = 0.02   # beyond the cell polygons; pixels are kept only for the block's own cells

_ll_to_igh = Transformer.from_crs(4326, IGH, always_xy=True)
_igh_to_ease = Transformer.from_crs(IGH, 6933, always_xy=True)


def igh_bbox(lon_min: float, lat_min: float, lon_max: float, lat_max: float) -> tuple[int, int, int, int]:
    """Homolosine bounding box (x_min, y_min, x_max, y_max) of a lon/lat box, edges densified."""
    lons = np.linspace(lon_min, lon_max, 25)
    lats = np.linspace(lat_min, lat_max, 25)
    edge_lon = np.concatenate([lons, lons, np.full(25, lon_min), np.full(25, lon_max)])
    edge_lat = np.concatenate([np.full(25, lat_min), np.full(25, lat_max), lats, lats])
    xs, ys = _ll_to_igh.transform(edge_lon, edge_lat)
    return int(np.floor(xs.min())), int(np.floor(ys.min())), int(np.ceil(xs.max())), int(np.ceil(ys.max()))


def pixel_cells(transform, shape: tuple[int, int]) -> np.ndarray:
    """EASE-2 9 km (row * N_COLS + col) of every pixel center of a Homolosine raster."""
    rows, cols = np.indices(shape)
    xs = transform.c + (cols + 0.5) * transform.a
    ys = transform.f + (rows + 0.5) * transform.e
    ex, ey = _igh_to_ease.transform(xs.ravel(), ys.ravel())
    erow = np.floor((grid.Y0 - np.asarray(ey)) / grid.RES_M).astype(np.int64)
    ecol = np.floor((np.asarray(ex) - grid.X0) / grid.RES_M).astype(np.int64)
    return (erow * grid.N_COLS + ecol).reshape(shape)


def zonal_stats(values: np.ndarray, cell_code: np.ndarray, wanted: dict[int, str]) -> pd.DataFrame:
    """Per-cell stats of a raster (0 = nodata). One row per wanted cell, even if it has no valid pixel."""
    df = pd.DataFrame({"code": cell_code.ravel(), "v": values.ravel().astype("float64")})
    df = df[df["code"].isin(wanted)]
    df.loc[df["v"] <= 0, "v"] = np.nan
    g = df.groupby("code")["v"]
    out = pd.DataFrame({
        "value_mean": g.mean(), "value_std": g.std(ddof=0),
        "value_p05": g.quantile(0.05), "value_p95": g.quantile(0.95),
        "n_valid": g.count(), "n_pixels": g.size(),
    }).reindex(list(wanted))
    out[["n_valid", "n_pixels"]] = out[["n_valid", "n_pixels"]].fillna(0).astype("int64")
    out.insert(0, "cell_id", [wanted[c] for c in out.index])
    return out.reset_index(drop=True)


def get_coverage(variable: str, coverage: str, box: tuple[int, int, int, int]) -> tuple[list, bytes]:
    params = [
        ("map", f"/map/{variable}.map"), ("SERVICE", "WCS"), ("VERSION", "2.0.1"),
        ("REQUEST", "GetCoverage"), ("COVERAGEID", coverage), ("FORMAT", "image/tiff"),
        ("SUBSET", f"X({box[0]},{box[2]})"), ("SUBSET", f"Y({box[1]},{box[3]})"),
        ("SUBSETTINGCRS", CRS_URI), ("OUTPUTCRS", CRS_URI),
    ]
    for attempt in range(4):
        r = requests.get(WCS, params=params, timeout=180)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/tiff"):
            return params, r.content
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"SoilGrids WCS failed for {coverage}: HTTP {r.status_code} {r.text[:200]}")


def handler(event, context=None):
    block, variable = event["block"], event["variable"]
    if variable not in VARIABLES:
        raise ValueError(f"unknown variable {variable}")
    cells = cells_of_block(load_cells(), block)
    out_name = f"{block}_{variable}.parquet"
    if not event.get("force") and any(
        k.endswith("/" + out_name) for k in s3io.list_keys("raw/soil_zonal/ingest_date=")
    ):
        return {"block": block, "variable": variable, "cached": True}

    box = igh_bbox(*cells_bbox(cells, PAD_DEG))
    wanted = {c["row"] * grid.N_COLS + c["col"]: c["cell_id"] for c in cells}
    zone_of = {c["cell_id"]: c["zone_id"] for c in cells}
    day = s3io.today()
    tif_prefix = f"raw/soil/ingest_date={day}/block={block}"
    frames, requests_log, codes = [], [], None
    for depth in DEPTHS:
        for stat in STATS:
            coverage = f"{variable}_{depth}_{stat}"
            params, body = get_coverage(variable, coverage, box)
            s3io.put_bytes(f"{tif_prefix}/{coverage}.tif", body, "image/tiff")
            requests_log.append({"url": WCS, "params": params})
            with rasterio.open(io.BytesIO(body)) as ds:
                arr = ds.read(1)
                if codes is None or codes.shape != arr.shape:
                    codes = pixel_cells(ds.transform, arr.shape)
            st = zonal_stats(arr, codes, wanted)
            st.insert(1, "variable", variable)
            st.insert(2, "depth", depth)
            st.insert(3, "stat", stat)
            frames.append(st)
            time.sleep(0.5)

    table = pd.concat(frames, ignore_index=True)
    table.insert(0, "zone_id", table["cell_id"].map(zone_of))
    buf = io.BytesIO()
    table.to_parquet(buf, index=False)
    s3io.put_bytes(f"raw/soil_zonal/ingest_date={day}/{out_name}", buf.getvalue())
    s3io.put_json(f"{tif_prefix}/{variable}.request.json", requests_log)
    empty = int((table["n_valid"] == 0).sum())
    return {"block": block, "variable": variable, "rows": len(table), "cells": len(cells),
            "rows_without_valid_pixels": empty, "min_pixels_per_cell": int(table["n_pixels"].min())}
