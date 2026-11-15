"""silver -> gold: pure functions (no I/O), used by the Glue job gold_build.

Python 3.9 / pandas 1.4.2 compatible. Gold = what the API reads through the Athena views v_*.
Indicators use the elevation-adjusted temperatures when available (an estimate, flagged per row).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from glue.lib import indicators as ind

COUNT_COLS = ["frost_days", "frost_days_m2", "heavy_rain_days", "ws_days", "windy_days", "dry_spell_max_d"]
PRECIP_SRC = "power"
SM_SRC_FALLBACK = "power_gwetroot"   # until SMAP L4 is in silver; compared only as percentiles


def hot_cols(thresholds: dict) -> list:
    return [f"hot_days_{int(h)}" for h in thresholds["hot_c"]]


def in_window(power_daily: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """Rows of power_daily inside analysis_window."""
    w = thresholds["analysis_window"]
    year = pd.to_datetime(power_daily["date"]).dt.year
    return power_daily[(year >= int(w["start_year"])) & (year <= int(w["end_year"]))]


def build_indicators_decade(power_daily: pd.DataFrame, cells: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """indicators_decade: one row per (cell, year, decade). Soil moisture = POWER GWETROOT percentile.

    silver power_daily covers raw_period (1991-2025); the indicators use only analysis_window (2016-2025),
    so the moisture percentiles keep the 10-year reference and dry spells start counting on Jan 1 of the
    first window year (decision D-2026-11-15).
    """
    lat = dict(zip(cells["cell_id"], cells["lat"]))
    power_daily = in_window(power_daily, thresholds)
    frames = []
    for (zone_id, cell_id), g in power_daily.groupby(["zone_id", "cell_id"], sort=True):
        daily = pd.DataFrame({
            "date": g["date"].to_numpy(), "tmax_c": g["tmax_adj_c"].to_numpy(),
            "tmin_c": g["tmin_adj_c"].to_numpy(), "tmean_c": g["tmean_adj_c"].to_numpy(),
            "precip_mm": g["precip_mm"].to_numpy(), "sm": g["gwetroot_frac"].to_numpy(),
            "wind_max_ms": g["wind_max_ms"].to_numpy(),
        })
        dec = ind.decade_indicators(daily, float(lat[cell_id]), thresholds)
        dec.insert(0, "zone_id", zone_id)
        dec.insert(1, "cell_id", cell_id)
        dec["temp_adj_applied"] = bool(g["temp_adj_applied"].all())
        dec["sm_src"] = np.where(dec["smp_mean"].notna(), SM_SRC_FALLBACK, None)
        frames.append(dec)
    out = pd.concat(frames, ignore_index=True)
    out["month"] = (out["decade"] - 1) // 3 + 1
    out["precip_src"] = PRECIP_SRC
    out["ndvi_mean"] = np.nan          # filled when MODIS NDVI is in silver
    out["bare_obs"] = np.nan
    for col in COUNT_COLS + hot_cols(thresholds) + ["bare_obs"]:
        out[col] = out[col].round().astype("Int64")
    cols = (["zone_id", "cell_id", "year", "decade", "month", "n_days", "tmax_mean", "tmin_mean",
             "frost_days", "frost_days_m2"] + hot_cols(thresholds)
            + ["precip_mm", "et0_mm", "p_minus_et0_mm", "heavy_rain_days", "dry_spell_max_d", "smp_mean",
               "ws_days", "wind_max_ms", "windy_days", "ndvi_mean", "bare_obs", "precip_src", "sm_src",
               "temp_adj_applied", "null_frac", "complete"])
    return out[cols]


def build_climatology(decades: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """climatology_decade: 36 rows per cell over the analysis window."""
    window = thresholds["analysis_window"]
    frames = []
    for (zone_id, cell_id), g in decades.groupby(["zone_id", "cell_id"], sort=True):
        numeric = g.copy()
        for col in COUNT_COLS + hot_cols(thresholds):
            numeric[col] = numeric[col].astype("float64")
        numeric = numeric.drop(columns=["bare_obs"])   # no NDVI yet -> no bare_prob
        clim = ind.climatology(numeric, thresholds, int(window["start_year"]), int(window["end_year"]))
        clim.insert(0, "zone_id", zone_id)
        clim.insert(1, "cell_id", cell_id)
        frames.append(clim)
    out = pd.concat(frames, ignore_index=True)
    out["bare_prob"] = np.nan
    out["month"] = (out["decade"] - 1) // 3 + 1
    out["n_years"] = out["n_years"].astype("int64")
    hot_prob = [f"hot_prob_{int(h)}" for h in thresholds["hot_c"]]
    cols = (["zone_id", "cell_id", "decade", "month", "frost_prob", "frost_m2_prob"] + hot_prob
            + ["ws_prob", "bare_prob", "heavy_rain_prob", "windy_prob", "precip_p10", "precip_p50",
               "precip_p90", "et0_p50", "smp_p10", "smp_p50", "smp_p90", "n_years", "vulnerable",
               "vulnerable_reasons"])
    return out[cols]


def build_indicators_year(decades: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """indicators_year: annual totals and maxima per cell."""
    d = decades.copy()
    d["tmax_x_days"] = d["tmax_mean"] * d["n_days"]
    d["tmin_x_days"] = d["tmin_mean"] * d["n_days"]
    sums = ["frost_days", "frost_days_m2", "heavy_rain_days", "ws_days", "windy_days"] + hot_cols(thresholds)
    agg = {c: (c, "sum") for c in sums}
    agg.update({
        "precip_mm": ("precip_mm", "sum"), "et0_mm": ("et0_mm", "sum"),
        "dry_spell_max_d": ("dry_spell_max_d", "max"), "wind_max_ms": ("wind_max_ms", "max"),
        "tmax_x_days": ("tmax_x_days", "sum"), "tmin_x_days": ("tmin_x_days", "sum"),
        "n_days": ("n_days", "sum"), "n_decades_complete": ("complete", "sum"),
        "temp_adj_applied": ("temp_adj_applied", "min"), "precip_src": ("precip_src", "first"),
        "sm_src": ("sm_src", "first"),
    })
    out = d.groupby(["zone_id", "cell_id", "year"], sort=True).agg(**agg).reset_index()
    out["tmax_mean"] = out.pop("tmax_x_days") / out["n_days"]
    out["tmin_mean"] = out.pop("tmin_x_days") / out["n_days"]
    out["p_minus_et0_mm"] = out["precip_mm"] - out["et0_mm"]
    out["n_decades_complete"] = out["n_decades_complete"].astype("int64")
    out["complete_year"] = out["n_decades_complete"] == 36
    out["temp_adj_applied"] = out["temp_adj_applied"].astype(bool)
    temp = np.where(out["temp_adj_applied"], "elevation_adjusted", "raw")
    out["source_flags"] = ("precip=" + out["precip_src"].astype(str) + ";sm=" + out["sm_src"].astype(str)
                           + ";temp=" + pd.Series(temp, index=out.index))
    cols = (["zone_id", "cell_id", "year", "tmax_mean", "tmin_mean", "frost_days", "frost_days_m2"]
            + hot_cols(thresholds)
            + ["precip_mm", "et0_mm", "p_minus_et0_mm", "heavy_rain_days", "dry_spell_max_d", "ws_days",
               "wind_max_ms", "windy_days", "n_days", "n_decades_complete", "complete_year", "source_flags"])
    return out[cols]


DAILY_COLS = ["zone_id", "cell_id", "date", "tmax_c", "tmin_c", "tmean_c", "tmax_adj_c", "tmin_adj_c",
              "tmean_adj_c", "temp_adj_applied", "precip_mm", "rad_mj_m2", "rh_pct", "wind_ms", "wind_max_ms",
              "gwetroot_frac", "et0_mm"]


def build_daily(power_daily: pd.DataFrame, cells: pd.DataFrame) -> pd.DataFrame:
    """daily: the full daily weather series per cell (raw_period, 1991-2025) for scenarios in the API.

    `*_adj_c` are the elevation-adjusted temperatures used by the indicators; the raw POWER values stay
    next to them. Rain, wind, radiation and humidity are the values of the shared ~55 km POWER cell.
    `et0_mm` = Hargreaves-Samani (FAO-56) of the adjusted temperatures at the cell latitude; inside the
    analysis window its sum per decade equals indicators_decade.et0_mm (except days filled by interpolation).
    """
    out = power_daily[[c for c in DAILY_COLS if c != "et0_mm"]].copy()
    lat = out["cell_id"].map(dict(zip(cells["cell_id"], cells["lat"]))).astype("float64")
    if lat.isna().any():
        raise ValueError("daily: cells without latitude")
    doy = pd.to_datetime(out["date"]).dt.day_of_year.to_numpy()
    ra = ind.extraterrestrial_radiation(lat.to_numpy(), doy)
    out["et0_mm"] = ind.et0_hargreaves(out["tmax_adj_c"], out["tmin_adj_c"], out["tmean_adj_c"], ra)
    out = out.sort_values(["cell_id", "date"]).reset_index(drop=True)
    if out.duplicated(["cell_id", "date"]).any():
        raise ValueError("daily: duplicated (cell_id, date)")
    return out


def validate_daily(daily: pd.DataFrame, n_cells: int, thresholds: dict) -> list:
    """daily covers raw_period completely for every cell; ET0 is never negative."""
    period = thresholds["raw_period"]
    dates = pd.to_datetime(daily["date"])
    n_days = len(pd.date_range(period["start"], period["end"], freq="D"))
    errors = []
    if len(daily) != n_cells * n_days:
        errors.append(f"daily: {len(daily)} rows, expected {n_cells * n_days}")
    if dates.min() != pd.Timestamp(period["start"]) or dates.max() != pd.Timestamp(period["end"]):
        errors.append(f"daily: dates {dates.min().date()}..{dates.max().date()}, expected raw_period")
    if (daily["et0_mm"] < 0).any():
        errors.append("daily: negative et0_mm")
    return errors


def build_sources(access_date: str, thresholds: dict, has_elevation: bool) -> pd.DataFrame:
    """sources: attribution of every dataset behind gold. `status`: in_use | pending | not_used."""
    w = thresholds["analysis_window"]
    period = "{}-{}".format(w["start_year"], w["end_year"])
    rows = [
        {"source_id": "nasa_power", "name": "NASA POWER Daily (comunidad AG)",
         "organization": "NASA Langley Research Center (LaRC)",
         "product_version": "POWER Daily API v2 (meteorología MERRA-2)",
         "url": "https://power.larc.nasa.gov/", "resolution": "0.5° x 0.625° (~55 km), diaria",
         "period": period, "license": "Datos abiertos de la NASA; citar NASA POWER",
         "data_class": "modelo (reanálisis MERRA-2)", "status": "in_use",
         "used_for": "temperatura, lluvia, viento, humedad de raíz (GWETROOT), ET0 derivada"},
        {"source_id": "soilgrids", "name": "SoilGrids 2.0", "organization": "ISRIC - World Soil Information",
         "product_version": "SoilGrids 2.0 (WCS)", "url": "https://soilgrids.org/",
         "resolution": "250 m, estático (0-5, 5-15, 15-30 cm)", "period": "estático",
         "license": "CC BY 4.0", "data_class": "estimación (modelo sobre perfiles de suelo)",
         "status": "in_use", "used_for": "textura, pH, carbono orgánico, nitrógeno, CEC, densidad aparente"},
        {"source_id": "copernicus_dem_glo90", "name": "Copernicus DEM GLO-90",
         "organization": "ESA / Copernicus (no NASA)", "product_version": "GLO-90 (COG en AWS Open Data)",
         "url": "https://registry.opendata.aws/copernicus-dem/", "resolution": "~90 m, estático",
         "period": "estático", "license": "Licencia Copernicus DEM (uso libre con atribución)",
         "data_class": "observación", "status": "in_use" if has_elevation else "pending",
         "used_for": ("elevación por celda para corregir la temperatura por altura; pendiente, orientación y "
                      "bajíos fríos (estimaciones)")},
        {"source_id": "smap_l4", "name": "SMAP L4 Global Surface and Root Zone Soil Moisture",
         "organization": "NASA JPL / GSFC, NSIDC DAAC", "product_version": "SPL4SMGP.008 (vía AppEEARS)",
         "url": "https://nsidc.org/data/spl4smgp", "resolution": "9 km, cada 3 h", "period": period,
         "license": "Datos abiertos de la NASA", "data_class": "observación asimilada en modelo",
         "status": "not_used",
         "used_for": ("no se integra en el MVP: AppEEARS no entregó datos a tiempo; la humedad de raíz "
                      "sale de POWER GWETROOT (modelo, ~55 km)")},
        {"source_id": "modis_ndvi", "name": "MODIS/Terra Vegetation Indices 16-Day",
         "organization": "NASA LP DAAC", "product_version": "MOD13Q1.061 (vía AppEEARS)",
         "url": "https://lpdaac.usgs.gov/products/mod13q1v061/", "resolution": "250 m, 16 días",
         "period": period, "license": "Datos abiertos de la NASA", "data_class": "observación",
         "status": "not_used",
         "used_for": ("no se integra en el MVP: AppEEARS no entregó datos a tiempo; ndvi_mean, "
                      "bare_obs y bare_prob quedan vacías")},
    ]
    out = pd.DataFrame(rows)
    out["access_date"] = access_date
    return out


# ---------- data quality (the job does not publish if any check fails) ----------
def validate_gold(decades: pd.DataFrame, clim: pd.DataFrame, years: pd.DataFrame, n_cells: int,
                  thresholds: dict) -> list:
    w = thresholds["analysis_window"]
    n_years = int(w["end_year"]) - int(w["start_year"]) + 1
    errors = []
    for name, df, key, expected in (
        ("indicators_decade", decades, ["cell_id", "year", "decade"], n_cells * n_years * 36),
        ("climatology_decade", clim, ["cell_id", "decade"], n_cells * 36),
        ("indicators_year", years, ["cell_id", "year"], n_cells * n_years),
    ):
        if len(df) != expected:
            errors.append(f"{name}: {len(df)} rows, expected {expected}")
        dup = int(df.duplicated(key).sum())
        if dup:
            errors.append(f"{name}: {dup} duplicated keys")
    prob_cols = [c for c in clim.columns if c.endswith("_prob") or "_prob_" in c]
    probs = clim[prob_cols].to_numpy(dtype="float64")
    if np.nanmin(probs) < 0 or np.nanmax(probs) > 1:
        errors.append("climatology_decade: probabilities outside [0, 1]")
    if clim["frost_prob"].isna().any() or clim["precip_p50"].isna().any():
        errors.append("climatology_decade: decades without frost_prob or precip_p50")
    if (decades["n_days"] < 8).any() or (decades["n_days"] > 11).any():
        errors.append("indicators_decade: decades with an impossible number of days")
    if (decades["et0_mm"] <= 0).any() or (decades["precip_mm"] < 0).any():
        errors.append("indicators_decade: non-positive ET0 or negative rain")
    incomplete = float((~decades["complete"]).mean())
    if incomplete > 0.05:
        errors.append(f"indicators_decade: {incomplete:.1%} incomplete decades")
    return errors
