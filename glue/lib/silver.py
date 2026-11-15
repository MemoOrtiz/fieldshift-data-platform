"""raw -> silver transformations: pure functions (no I/O), used by the Glue job silver_build.

Python 3.9 / pandas 1.4.2 compatible. Silver rules: clean units in the column name, fill values -> NaN,
dates in UTC, one row per key, every table carries zone_id and cell_id.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from glue.lib.indicators import usle_k_williams

LEVEL = "cell_9km"
RESOLUTION_M = 9008

POWER_COLUMNS = {
    "T2M_MAX": "tmax_c", "T2M_MIN": "tmin_c", "T2M": "tmean_c", "PRECTOTCORR": "precip_mm",
    "ALLSKY_SFC_SW_DWN": "rad_mj_m2", "RH2M": "rh_pct", "WS2M": "wind_ms", "WS10M_MAX": "wind_max_ms",
    "GWETROOT": "gwetroot_frac",
}
POWER_FILL = -999.0

# SoilGrids stores integers: native unit / divisor = silver unit (ISRIC SoilGrids FAQ).
SOIL_VARS = {
    "clay": ("clay_pct", 10.0), "sand": ("sand_pct", 10.0), "silt": ("silt_pct", 10.0),
    "soc": ("soc_g_kg", 10.0), "nitrogen": ("nitrogen_g_kg", 100.0), "cec": ("cec_cmol_kg", 10.0),
    "phh2o": ("ph", 10.0), "bdod": ("bdod_kg_dm3", 100.0),
    # water content at -33 / -1500 kPa: 10^-3 cm3/cm3 (= 1 mm/m) -> m3/m3 (ISRIC FAQ, checked 15-nov-2026)
    "wv0033": ("wv0033_m3m3", 1000.0), "wv1500": ("wv1500_m3m3", 1000.0),
}
SOIL_STATS = {"mean": "", "Q0.05": "_p05", "Q0.95": "_p95"}
SOIL_DEPTHS = {"0-5cm": (0, 5), "5-15cm": (5, 15), "15-30cm": (15, 30)}
OM_FACTOR = 1.724          # organic matter ~ organic carbon x 1.724 (van Bemmelen; an approximation)
LOW_COVERAGE_PCT = 80.0    # below this share of valid 250 m pixels the cell is flagged

RANGES = {  # data quality ranges (+ generous physical bounds for the rest)
    "tmin_c": (-30.0, 45.0), "tmax_c": (-25.0, 55.0), "precip_mm": (0.0, 500.0), "rh_pct": (0.0, 100.0),
    "gwetroot_frac": (0.0, 1.0), "wind_max_ms": (0.0, 60.0), "rad_mj_m2": (0.0, 45.0),
    "ph": (3.0, 10.0), "clay_pct": (0.0, 100.0), "sand_pct": (0.0, 100.0), "silt_pct": (0.0, 100.0),
    "soc_g_kg": (0.0, 600.0), "bdod_kg_dm3": (0.2, 2.2),
    "wv0033_m3m3": (0.0, 0.7), "wv1500_m3m3": (0.0, 0.7), "awc_mm_per_m": (0.0, 400.0),
    "k_factor": (0.0, 0.1),
}


# ---------- POWER ----------
def power_json_to_daily(data: dict) -> pd.DataFrame:
    """One POWER daily-point response -> DataFrame (date + silver columns), fill value -> NaN."""
    params = data["properties"]["parameter"]
    missing = [p for p in POWER_COLUMNS if p not in params]
    if missing:
        raise ValueError(f"POWER response without parameters: {missing}")
    df = pd.DataFrame({col: pd.Series(params[p], dtype="float64") for p, col in POWER_COLUMNS.items()})
    df = df.replace(POWER_FILL, np.nan)
    df.insert(0, "date", pd.to_datetime(df.index, format="%Y%m%d"))
    return df.reset_index(drop=True)


def power_elevation(data: dict) -> float:
    """Mean elevation (m) of the POWER/MERRA-2 cell, as returned in the response geometry."""
    return float(data["geometry"]["coordinates"][2])


def build_power_square_daily(series_by_key: dict, start_year: int, end_year: int) -> pd.DataFrame:
    """Silver power_square_daily: ONE series per POWER cell (~55 km square), raw values, inside the years.

    Every 9 km cell of a square shares rain, wind, radiation, humidity and raw temperature (decision C4);
    the per-cell elevation correction lives in silver cells (temp_delta_c) and is applied by gold / the views.
    """
    frames = []
    for key in sorted(series_by_key):
        s = series_by_key[key]
        s = s[(s["date"].dt.year >= start_year) & (s["date"].dt.year <= end_year)].copy()
        s.insert(0, "power_key", key)
        frames.append(s)
    out = pd.concat(frames, ignore_index=True)
    out["level"] = "power_cell"
    return out.sort_values(["power_key", "date"]).reset_index(drop=True)


# ---------- cells / zones ----------
def build_cells(cells_csv: pd.DataFrame, cell_map: pd.DataFrame, power_elev: dict,
                cell_elev: dict = None, cell_elev_source: str = None,
                lapse_c_per_km: float = 6.5) -> pd.DataFrame:
    """Silver cells: grid cell + its POWER cell, elevations and how many cells share that climate series.

    temp_delta_c = lapse * (cell_elev - power_elev) / 1000 (degC to SUBTRACT from the POWER temperature);
    0.0 and temp_adj_applied = False while the cell has no DEM elevation. Same float expression and order as
    the former per-cell power_daily, so adjusted temperatures stay bit-identical.
    """
    out = cells_csv.merge(cell_map[["cell_id", "power_cell_lat", "power_cell_lon", "power_key"]],
                          on="cell_id", how="left", validate="one_to_one")
    if out["power_key"].isna().any():
        raise ValueError("cells without POWER cell in cell_map")
    out["power_elev_m"] = out["power_key"].map(power_elev).astype("float64")
    out["cell_elev_m"] = out["cell_id"].map(cell_elev or {}).astype("float64")
    sources = [cell_elev_source if pd.notna(v) else None for v in out["cell_elev_m"]]
    out["cell_elev_source"] = pd.Series(sources, index=out.index, dtype="object")
    out["climate_shared_by_n_cells"] = out.groupby("power_key")["cell_id"].transform("count").astype("int64")
    has_elev = out["cell_elev_m"].notna() & out["power_elev_m"].notna()
    delta = lapse_c_per_km * (out["cell_elev_m"] - out["power_elev_m"]) / 1000.0
    out["temp_delta_c"] = delta.where(has_elev, 0.0).astype("float64")
    out["temp_adj_applied"] = has_elev.astype(bool)
    out["lapse_c_per_km"] = float(lapse_c_per_km)
    cols = ["zone_id", "cell_id", "row", "col", "lat", "lon", "geometry_wkt", "cell_elev_m",
            "cell_elev_source", "power_cell_lat", "power_cell_lon", "power_key", "power_elev_m",
            "climate_shared_by_n_cells", "temp_delta_c", "temp_adj_applied", "lapse_c_per_km",
            "level", "resolution_m"]
    return out[cols]


def build_zones(zones: list, cells: pd.DataFrame) -> pd.DataFrame:
    n = cells.groupby("zone_id")["cell_id"].nunique()
    rows = []
    for z in zones:
        lon_min, lat_min, lon_max, lat_max = z["bbox"]
        rows.append({"zone_id": z["zone_id"], "name": z["name"], "state": z.get("state"),
                     "municipalities": ", ".join(z.get("municipalities", [])),
                     "lon_min": lon_min, "lat_min": lat_min, "lon_max": lon_max, "lat_max": lat_max,
                     "n_cells": int(n.get(z["zone_id"], 0))})
    return pd.DataFrame(rows)


# ---------- SoilGrids ----------
def usda_texture_class(sand: float, clay: float, silt: float):
    """USDA soil texture class from sand/clay/silt percentages (None if any is missing)."""
    if any(pd.isna(v) for v in (sand, clay, silt)):
        return None
    if silt + 1.5 * clay < 15:
        return "sand"
    if silt + 2 * clay < 30:
        return "loamy sand"
    if (7 <= clay < 20 and sand > 52) or (clay < 7 and silt < 50):
        return "sandy loam"
    if 7 <= clay < 27 and 28 <= silt < 50 and sand <= 52:
        return "loam"
    if (silt >= 50 and 12 <= clay < 27) or (50 <= silt < 80 and clay < 12):
        return "silt loam"
    if silt >= 80 and clay < 12:
        return "silt"
    if 20 <= clay < 35 and silt < 28 and sand > 45:
        return "sandy clay loam"
    if 27 <= clay < 40 and 20 < sand <= 45:
        return "clay loam"
    if 27 <= clay < 40 and sand <= 20:
        return "silty clay loam"
    if clay >= 35 and sand > 45:
        return "sandy clay"
    if clay >= 40 and silt >= 40:
        return "silty clay"
    return "clay"


def build_soil(zonal: pd.DataFrame) -> pd.DataFrame:
    """Silver soil: one row per (cell, depth) from the long zonal table written by ingest_soil.

    `x` = cell mean of the SoilGrids mean layer; `x_p05` / `x_p95` = cell mean of the Q0.05 / Q0.95
    prediction layers (uncertainty of the SoilGrids model, not spread inside the cell).
    """
    z = zonal[zonal["variable"].isin(SOIL_VARS) & zonal["stat"].isin(SOIL_STATS)].copy()
    z["column"] = [SOIL_VARS[v][0] + SOIL_STATS[s] for v, s in zip(z["variable"], z["stat"])]
    z["value"] = z["value_mean"] / z["variable"].map(lambda v: SOIL_VARS[v][1])
    key = ["zone_id", "cell_id", "depth"]
    if z.duplicated(key + ["column"]).any():
        raise ValueError("duplicated (cell, depth, variable, stat) in soil zonal table")
    wide = z.pivot(index=key, columns="column", values="value").reset_index()
    wide.columns.name = None

    means = z[z["stat"] == "mean"].copy()
    means["valid_pct"] = 100.0 * means["n_valid"] / means["n_pixels"].where(means["n_pixels"] > 0)
    cov = means.groupby(key).agg(valid_pixel_pct=("valid_pct", "min"), n_pixels=("n_pixels", "min"))
    wide = wide.merge(cov.reset_index(), on=key, how="left")

    wide["depth_cm"] = wide["depth"].str.replace("cm", "", regex=False)
    wide["depth_top_cm"] = wide["depth"].map(lambda d: SOIL_DEPTHS[d][0]).astype("int64")
    wide["depth_bottom_cm"] = wide["depth"].map(lambda d: SOIL_DEPTHS[d][1]).astype("int64")
    wide["om_pct_est"] = wide["soc_g_kg"] * OM_FACTOR / 10.0
    # plant-available water: field capacity (-33 kPa) minus wilting point (-1500 kPa), mm per m of soil
    wide["awc_mm_per_m"] = (wide["wv0033_m3m3"] - wide["wv1500_m3m3"]) * 1000.0
    wide["k_factor"] = usle_k_williams(wide["sand_pct"], wide["silt_pct"], wide["clay_pct"],
                                       wide["soc_g_kg"] / 10.0)
    wide["texture_class"] = [usda_texture_class(s, c, si) for s, c, si in
                             zip(wide["sand_pct"], wide["clay_pct"], wide["silt_pct"])]
    wide["low_coverage"] = wide["valid_pixel_pct"] < LOW_COVERAGE_PCT
    wide["level"] = LEVEL
    wide["resolution_m"] = RESOLUTION_M

    value_cols = [name + suffix for name, _ in SOIL_VARS.values() for suffix in SOIL_STATS.values()]
    cols = (["zone_id", "cell_id", "depth_cm", "depth_top_cm", "depth_bottom_cm"] + value_cols
            + ["om_pct_est", "awc_mm_per_m", "k_factor", "texture_class", "valid_pixel_pct", "n_pixels",
               "low_coverage", "level", "resolution_m"])
    return wide[cols].sort_values(["cell_id", "depth_top_cm"]).reset_index(drop=True)


# ---------- terrain (Copernicus DEM GLO-90, computed in ingest_elevation terrain mode) ----------
TERRAIN_COLS = ["elev_mean_m", "elev_min_m", "elev_max_m", "elev_std_m", "slope_mean_pct", "slope_p90_pct",
                "aspect_dominant", "aspect_dominant_share", "cold_air_pooling_share", "n_pixels"]


def build_terrain(raw: pd.DataFrame, cells: pd.DataFrame) -> pd.DataFrame:
    """Silver terrain: one row per cell. aspect_dominant NULL = flat cell (no pixel above the slope limit)."""
    out = cells[["zone_id", "cell_id"]].merge(raw[["cell_id"] + TERRAIN_COLS + ["source_id"]],
                                              on="cell_id", how="left", validate="one_to_one")
    out["n_pixels"] = out["n_pixels"].astype("Int64")
    out["level"] = LEVEL
    out["resolution_m"] = RESOLUTION_M
    return out.sort_values("cell_id").reset_index(drop=True)


def validate_terrain(df: pd.DataFrame, n_cells: int) -> list:
    errors = check_unique(df, ["cell_id"], "terrain")
    if len(df) != n_cells or df["elev_mean_m"].isna().any():
        errors.append(f"terrain: {len(df)} rows / {int(df['elev_mean_m'].isna().sum())} without DEM, "
                      f"expected {n_cells} complete")
    if not (df["elev_min_m"] <= df["elev_mean_m"]).all() or not (df["elev_mean_m"] <= df["elev_max_m"]).all():
        errors.append("terrain: elev_mean_m outside [elev_min_m, elev_max_m]")
    if (df["slope_mean_pct"] < 0).any() or (df["slope_p90_pct"] < 0).any():
        errors.append("terrain: negative slope")
    if not df["cold_air_pooling_share"].between(0, 1).all():
        errors.append("terrain: cold_air_pooling_share outside [0, 1]")
    bad = set(df["aspect_dominant"].dropna()) - {"N", "NE", "E", "SE", "S", "SO", "O", "NO"}
    if bad:
        errors.append(f"terrain: unknown aspect labels {sorted(bad)}")
    return errors


# ---------- data quality (the job does not publish if any check fails) ----------
def check_unique(df: pd.DataFrame, key: list, table: str) -> list:
    n = int(df.duplicated(key).sum())
    return [f"{table}: {n} duplicated keys {key}"] if n else []


def check_ranges(df: pd.DataFrame, table: str) -> list:
    errors = []
    for col, (lo, hi) in RANGES.items():
        for c in (col, col + "_p05", col + "_p95"):
            if c in df.columns:
                bad = int(((df[c] < lo) | (df[c] > hi)).sum())
                if bad:
                    errors.append(f"{table}.{c}: {bad} values outside [{lo}, {hi}]")
    return errors


def check_no_fill(df: pd.DataFrame, table: str) -> list:
    num = df.select_dtypes(include="number")
    bad = int(num.isin([-999, -9999]).sum().sum())
    return [f"{table}: {bad} fill values (-999 / -9999) left"] if bad else []


def validate_power_square_daily(df: pd.DataFrame, power_keys: set, start_year: int, end_year: int,
                                table: str = "power_square_daily") -> list:
    """One full series per POWER square: unique key, every square and every day, ranges, no fill values."""
    errors = check_unique(df, ["power_key", "date"], table)
    errors += check_ranges(df, table) + check_no_fill(df, table)
    bad = int((df["tmax_c"] < df["tmin_c"]).sum())
    if bad:
        errors.append(f"{table}: {bad} days with tmax < tmin")
    if set(df["power_key"]) != set(power_keys):
        missing = sorted(set(power_keys) - set(df["power_key"]))
        errors.append(f"{table}: {df['power_key'].nunique()} squares, expected {len(power_keys)}; "
                      f"missing {missing[:5]}")
    n_days = len(pd.date_range(f"{start_year}-01-01", f"{end_year}-12-31", freq="D"))
    per_key = df.groupby("power_key")["date"].nunique()
    if len(df) != len(power_keys) * n_days or (per_key != n_days).any():
        errors.append(f"{table}: {len(df)} rows, expected {len(power_keys)} squares x {n_days} days")
    null_frac = df[["tmax_c", "tmin_c", "precip_mm"]].isna().mean().max()
    if null_frac > 0.05:
        errors.append(f"{table}: {null_frac:.1%} nulls in core variables")
    return errors


def validate_soil(df: pd.DataFrame, n_cells: int) -> list:
    errors = check_unique(df, ["cell_id", "depth_cm"], "soil")
    errors += check_ranges(df, "soil") + check_no_fill(df, "soil")
    if len(df) != n_cells * len(SOIL_DEPTHS):
        errors.append(f"soil: {len(df)} rows, expected {n_cells * len(SOIL_DEPTHS)}")
    total = df["clay_pct"] + df["sand_pct"] + df["silt_pct"]
    bad = int(((total < 95) | (total > 105)).sum())
    if bad:
        errors.append(f"soil: {bad} rows where sand+silt+clay is outside 95-105 %")
    if df["ph"].isna().any() or df["texture_class"].isna().any():
        errors.append("soil: cells without pH or texture")
    if df["awc_mm_per_m"].isna().any() or (df["awc_mm_per_m"] <= 0).any():
        errors.append("soil: awc_mm_per_m missing or not positive (wv0033 must exceed wv1500)")
    if df["k_factor"].isna().any():
        errors.append("soil: cells without k_factor")
    return errors
