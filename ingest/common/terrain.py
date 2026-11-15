"""Terrain per 9 km cell from a lon/lat DEM: pure functions (numpy/pandas only, no I/O).

Used by ingest_elevation with {"terrain": true}. Parameters come from config/thresholds.yaml (`terrain`):
they are design parameters, not scientific facts. "Cold-air pooling" is an estimate from topography only.
Raster convention: row 0 is the north edge (rows grow southward), columns grow eastward.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

M_PER_DEG_LAT = 111_320.0
SECTORS = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]   # Spanish labels (O = oeste)


def pixel_size_m(res_deg: float, lat_deg) -> tuple[float, np.ndarray]:
    """(dy, dx) in meters of a lon/lat pixel; dx depends on latitude (one value per row)."""
    dy = res_deg * M_PER_DEG_LAT
    return dy, dy * np.cos(np.radians(np.asarray(lat_deg, dtype="float64")))


def gradients(dem: np.ndarray, dy_m: float, dx_m) -> tuple[np.ndarray, np.ndarray]:
    """(dz/d_east, dz/d_north), central differences (one-sided at the edges). dx_m: scalar or one per row."""
    z = np.asarray(dem, dtype="float64")
    dz_drow, dz_dcol = np.gradient(z)
    dx = np.asarray(dx_m, dtype="float64")
    if dx.ndim == 1:
        dx = dx[:, None]
    return dz_dcol / dx, -dz_drow / dy_m


def slope_pct(dz_de: np.ndarray, dz_dn: np.ndarray) -> np.ndarray:
    """Slope in percent: 100 * |grad z|."""
    return 100.0 * np.hypot(dz_de, dz_dn)


def aspect_deg(dz_de: np.ndarray, dz_dn: np.ndarray) -> np.ndarray:
    """Direction the slope faces (downhill), degrees clockwise from north (0 = N, 90 = E)."""
    return np.degrees(np.arctan2(-dz_de, -dz_dn)) % 360.0


def aspect_sector(aspect: np.ndarray) -> np.ndarray:
    """Index 0..7 into SECTORS (N, NE, ..., NO); NaN -> -1."""
    a = np.asarray(aspect, dtype="float64")
    idx = np.floor(((a + 22.5) % 360.0) / 45.0)
    return np.where(np.isnan(a), -1, idx).astype(np.int64)


def box_mean(arr: np.ndarray, radius_px: int) -> np.ndarray:
    """Mean of a (2r+1) x (2r+1) window around each pixel, ignoring NaN and truncated at the edges."""
    a = np.asarray(arr, dtype="float64")
    valid = np.isfinite(a)
    r = int(radius_px)

    def window_sum(x):
        c = np.pad(x, ((1, 0), (1, 0))).cumsum(0).cumsum(1)   # integral image
        n_rows, n_cols = x.shape
        r0 = np.clip(np.arange(n_rows) - r, 0, n_rows)
        r1 = np.clip(np.arange(n_rows) + r + 1, 0, n_rows)
        c0 = np.clip(np.arange(n_cols) - r, 0, n_cols)
        c1 = np.clip(np.arange(n_cols) + r + 1, 0, n_cols)
        return c[r1][:, c1] - c[r0][:, c1] - c[r1][:, c0] + c[r0][:, c0]

    s = window_sum(np.where(valid, a, 0.0))
    n = window_sum(valid.astype("float64"))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, s / n, np.nan)


def cold_pool_mask(dem: np.ndarray, slope: np.ndarray, pixel_m: float, window_m: float, depth_m: float,
                   max_slope_pct: float) -> np.ndarray:
    """Pixels in a hollow: more than depth_m below the mean of a ~window_m window and nearly flat."""
    radius = max(1, round(window_m / 2.0 / pixel_m))
    local = box_mean(dem, radius)
    return (np.asarray(dem) < local - depth_m) & (np.asarray(slope) < max_slope_pct)


def terrain_pixels(dem: np.ndarray, res_deg: float, row_lat: np.ndarray, params: dict) -> dict:
    """Per-pixel slope (%), aspect sector (-1 if flatter than aspect_min_slope_pct) and cold-pool flag."""
    dy, dx = pixel_size_m(res_deg, row_lat)
    dz_de, dz_dn = gradients(dem, dy, dx)
    slope = slope_pct(dz_de, dz_dn)
    sector = aspect_sector(aspect_deg(dz_de, dz_dn))
    sector = np.where(slope > float(params["aspect_min_slope_pct"]), sector, -1)
    pool = cold_pool_mask(dem, slope, float((dy + float(np.mean(dx))) / 2.0), float(params["pool_window_m"]),
                          float(params["pool_depth_m"]), float(params["pool_max_slope_pct"]))
    return {"slope_pct": slope, "sector": sector, "cold_pool": pool}


def aggregate_terrain(px: pd.DataFrame) -> pd.DataFrame:
    """Per-cell terrain from a pixel table with columns code, elev, slope_pct, sector, cold_pool."""
    px = px[np.isfinite(px["elev"]) & np.isfinite(px["slope_pct"])]
    g = px.groupby("code")
    out = pd.DataFrame({
        "elev_mean_m": g["elev"].mean(), "elev_min_m": g["elev"].min(), "elev_max_m": g["elev"].max(),
        "elev_std_m": g["elev"].std(ddof=0),
        "slope_mean_pct": g["slope_pct"].mean(), "slope_p90_pct": g["slope_pct"].quantile(0.9),
        "cold_air_pooling_share": g["cold_pool"].mean().astype("float64"),
        "n_pixels": g.size().astype("int64"),
    })
    sloped = px[px["sector"] >= 0]
    counts = sloped.groupby(["code", "sector"]).size().reset_index(name="n")
    counts = counts.sort_values(["code", "n", "sector"], ascending=[True, False, True])
    dominant = counts.drop_duplicates("code").set_index("code")
    out["aspect_dominant"] = dominant["sector"].reindex(out.index).map(
        lambda s: SECTORS[int(s)] if pd.notna(s) else None)
    out["aspect_dominant_share"] = (dominant["n"].reindex(out.index)
                                    / sloped.groupby("code").size().reindex(out.index)).astype("float64")
    return out
