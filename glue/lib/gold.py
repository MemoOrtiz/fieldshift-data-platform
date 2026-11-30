"""silver -> gold: pure functions (no I/O), used by the Glue job gold_build.

Python 3.9 / pandas 1.4.2 compatible. Gold = what the API reads through the Athena views v_*.
Indicators use the elevation-adjusted temperatures when available (an estimate, flagged per row).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from glue.lib import indicators as ind

COUNT_COLS = ["frost_days", "frost_days_m2", "heavy_rain_days", "ws_days", "windy_days", "dry_spell_max_d",
              "frost_risk_days"]
PRECIP_SRC = "power"
SM_SRC_FALLBACK = "power_gwetroot"   # until SMAP L4 is in silver; compared only as percentiles


def hot_cols(thresholds: dict) -> list:
    return [f"hot_days_{int(h)}" for h in thresholds["hot_c"]]


def in_window(power_daily: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """Rows of a daily table (per cell or per square) inside analysis_window."""
    w = thresholds["analysis_window"]
    year = pd.to_datetime(power_daily["date"]).dt.year
    return power_daily[(year >= int(w["start_year"])) & (year <= int(w["end_year"]))]


# ---------- POWER squares -> 9 km cells (decision C4) ----------
SQUARE_COLS = ["tmax_c", "tmin_c", "tmean_c", "precip_mm", "rad_mj_m2", "rh_pct", "wind_ms", "wind_max_ms",
               "gwetroot_frac"]


def expand_to_cells(square_daily: pd.DataFrame, cells: pd.DataFrame) -> pd.DataFrame:
    """Per-cell daily series from the per-square table: each cell takes its square's series and subtracts its
    temp_delta_c from the three temperatures. Same shape and values as the former silver power_daily.

    cells needs: zone_id, cell_id, power_key, temp_delta_c, temp_adj_applied.
    """
    c = cells[["zone_id", "cell_id", "power_key", "temp_delta_c", "temp_adj_applied"]]
    out = c.merge(square_daily[["power_key", "date"] + SQUARE_COLS], on="power_key", how="inner")
    for t in ("tmax", "tmin", "tmean"):
        out[f"{t}_adj_c"] = out[f"{t}_c"] - out["temp_delta_c"]
    out["temp_adj_applied"] = out["temp_adj_applied"].astype(bool)
    cols = (["zone_id", "cell_id", "date"] + SQUARE_COLS + ["tmax_adj_c", "tmin_adj_c", "tmean_adj_c",
                                                             "temp_adj_applied"])
    return out[cols].sort_values(["cell_id", "date"]).reset_index(drop=True)


def build_indicators_batched(square_daily: pd.DataFrame, cells: pd.DataFrame, thresholds: dict,
                             batch_size: int = 200, log=None):
    """(indicators_decade, climatology_decade, indicators_year) for all cells, ~batch_size cells at a time.

    The squares are cut to analysis_window first, so a batch holds batch_size x ~3,650 rows. Every function
    below works one cell at a time, so the result does not depend on the batch size.
    """
    window = in_window(square_daily, thresholds)
    cells = cells.sort_values("cell_id").reset_index(drop=True)
    decs, clims, years = [], [], []
    for start in range(0, len(cells), batch_size):
        batch = cells.iloc[start:start + batch_size]
        per_cell = expand_to_cells(window[window["power_key"].isin(set(batch["power_key"]))], batch)
        dec = build_indicators_decade(per_cell, batch, thresholds)
        decs.append(dec)
        clims.append(build_climatology(dec, thresholds))
        years.append(build_indicators_year(dec, thresholds))
        if log:
            log(f"indicators: cells {start + 1}-{start + len(batch)} of {len(cells)}")
    return (pd.concat(decs, ignore_index=True), pd.concat(clims, ignore_index=True),
            pd.concat(years, ignore_index=True))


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
               "temp_adj_applied", "null_frac", "complete", "frost_risk_days"])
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
               "vulnerable_reasons", "frost_risk_prob"])
    return out[cols]


def build_indicators_year(decades: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """indicators_year: annual totals and maxima per cell."""
    d = decades.copy()
    d["tmax_x_days"] = d["tmax_mean"] * d["n_days"]
    d["tmin_x_days"] = d["tmin_mean"] * d["n_days"]
    sums = (["frost_days", "frost_days_m2", "heavy_rain_days", "ws_days", "windy_days", "frost_risk_days"]
            + hot_cols(thresholds))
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
               "wind_max_ms", "windy_days", "n_days", "n_decades_complete", "complete_year", "source_flags",
               "frost_risk_days"])
    return out[cols]


DAILY_COLS = ["zone_id", "cell_id", "date", "tmax_c", "tmin_c", "tmean_c", "tmax_adj_c", "tmin_adj_c",
              "tmean_adj_c", "temp_adj_applied", "precip_mm", "rad_mj_m2", "rh_pct", "wind_ms", "wind_max_ms",
              "gwetroot_frac", "et0_mm"]


def build_daily(power_daily: pd.DataFrame, cells: pd.DataFrame) -> pd.DataFrame:
    """REFERENCE implementation of the view v_cell_daily (tests only; gold no longer stores it per cell).

    Gold keeps power_square_daily (one series per POWER square) and v_cell_daily joins it with cells and
    computes *_adj_c and et0_mm in SQL; tests/athena check that the SQL equals this function.
    Input: the per-cell frame of expand_to_cells.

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


def validate_square_daily(square: pd.DataFrame, cells: pd.DataFrame, thresholds: dict) -> list:
    """power_square_daily covers raw_period for every square used by a cell; ET0 of the view can't be < 0.

    ET0 (Hargreaves) is negative only if tmean_adj < -17.8 C, so the coldest square day minus the largest
    cell correction must stay above it. Every cell must find its square (the view is an inner join).
    """
    period = thresholds["raw_period"]
    dates = pd.to_datetime(square["date"])
    n_days = len(pd.date_range(period["start"], period["end"], freq="D"))
    keys = set(cells["power_key"])
    errors = []
    if set(square["power_key"]) != keys:
        errors.append(f"power_square_daily: squares {square['power_key'].nunique()} != "
                      f"{len(keys)} used by cells")
    if len(square) != len(keys) * n_days or square.duplicated(["power_key", "date"]).any():
        errors.append(f"power_square_daily: {len(square)} rows, expected {len(keys)} x {n_days} unique")
    if dates.min() != pd.Timestamp(period["start"]) or dates.max() != pd.Timestamp(period["end"]):
        errors.append(f"power_square_daily: dates {dates.min().date()}..{dates.max().date()}, "
                      "expected raw_period")
    coldest = square.groupby("power_key")["tmean_c"].min()
    worst = (cells["power_key"].map(coldest) - cells["temp_delta_c"]).min()
    if worst <= -17.8:
        errors.append(f"cells: adjusted tmean down to {worst:.1f} C -> negative ET0 in v_cell_daily")
    if cells["temp_delta_c"].isna().any():
        errors.append("cells: temp_delta_c missing")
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


# ---------- v_cell_month and v_cell_climate_summary (gold v2.1) ----------
# Ready-made inputs for the API profile (`by_month` blocks, frost dates, annual rain/heat/wind summaries),
# so BE does not have to scan v_cell_daily. Same definitions as the rest of gold: frost = Tmin_adj < frost_c,
# heavy rain = precip > heavy_rain_mm, hot = Tmax_adj > X. Elevation-adjusted temperatures throughout.
MONTH_KEY = ["zone_id", "cell_id", "month"]


def month_cols(thresholds: dict) -> list:
    hot = [f"mean_days_over_{int(h)}c" for h in thresholds["climate_views"]["month_hot_c"]]
    return (MONTH_KEY + ["n_years", "frost_prob", "frost_risk_prob", "frost_severe_prob", "mean_frost_days",
                         "mean_frost_risk_days", "mean_severe_frost_days", "record_tmin_c", "mean_tmax_c",
                         "mean_tmin_c", "record_tmax_c", "mean_gdd_base10"] + hot
            + ["mean_precip_mm", "p20_precip_mm", "p80_precip_mm", "mean_heavy_rain_days",
               "mean_daily_max_wind_kmh", "record_wind_kmh", "mean_solar_mj_m2_day", "mean_dli_mol_m2_day",
               "mean_et0_mm", "mean_p_minus_et0_mm"])


def summary_cols(thresholds: dict) -> list:
    rl = [f"wind_return_{int(p)}y_kmh" for p in thresholds["climate_views"]["return_periods"]]
    return (["zone_id", "cell_id", "years_first", "years_last", "n_years",
             "last_spring_frost_doy_p10", "last_spring_frost_doy_p50", "last_spring_frost_doy_p90",
             "first_fall_frost_doy_p10", "first_fall_frost_doy_p50", "first_fall_frost_doy_p90",
             "n_years_spring_frost", "n_years_fall_frost", "frost_free_days_p10", "frost_free_days_p50",
             "share_years_without_frost",
             "annual_precip_mean_mm", "annual_precip_p20_mm", "annual_precip_p80_mm", "annual_precip_cv",
             "precip_trend_mm_per_decade", "wet_day_p95_mm", "days_per_year_over_25mm",
             "days_per_year_over_50mm", "rainy_months",
             "annual_tmean_c", "tmean_trend_c_per_decade", "hottest_month", "annual_gdd_base10",
             "windiest_month", "annual_max_wind_mean_kmh", "record_wind_kmh"] + rl
            + ["n_years_wind", "annual_mean_dli_mol_m2_day"])


def _flag(cond: pd.Series, src: pd.Series) -> pd.Series:
    """1.0 / 0.0 per day, NaN when the source value is missing (a missing day never counts)."""
    return cond.astype("float64").where(src.notna())


def enrich_daily(per_cell: pd.DataFrame, cells: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """Per-cell daily frame (expand_to_cells) + calendar, ET0, GDD, DLI and the daily event flags."""
    cv = thresholds["climate_views"]
    d = per_cell.copy()
    dt = pd.to_datetime(d["date"])
    d["year"], d["month"], d["doy"] = dt.dt.year, dt.dt.month, dt.dt.day_of_year
    lat = d["cell_id"].map(dict(zip(cells["cell_id"], cells["lat"]))).astype("float64")
    ra = ind.extraterrestrial_radiation(lat.to_numpy(), d["doy"].to_numpy())
    d["et0_mm"] = ind.et0_hargreaves(d["tmax_adj_c"], d["tmin_adj_c"], d["tmean_adj_c"], ra)
    d["gdd"] = ind.gdd_daily(d["tmean_adj_c"], float(cv["gdd_base_c"]), float(cv["gdd_cap_c"]))
    d["dli"] = ind.dli_mol_m2_day(d["rad_mj_m2"], float(cv["par_fraction"]), float(cv["par_mol_per_mj"]))
    tmin, tmax, p = d["tmin_adj_c"], d["tmax_adj_c"], d["precip_mm"]
    d["f_frost"] = _flag(tmin < float(thresholds["frost_c"]), tmin)
    d["f_frost_risk"] = _flag(tmin <= float(thresholds["frost_risk_c"]), tmin)
    d["f_frost_severe"] = _flag(tmin < float(thresholds["frost_hard_c"]), tmin)
    for h in cv["month_hot_c"]:
        d[f"f_hot_{int(h)}"] = _flag(tmax > float(h), tmax)
    d["f_heavy"] = _flag(p > float(thresholds["heavy_rain_mm"]), p)
    d["f_very_heavy"] = _flag(p > float(cv["very_heavy_rain_mm"]), p)
    return d


def build_climate_month(d: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """climate_month: one row per (cell, month) over analysis_window. Probability = fraction of years with at
    least one event in that month (computed on daily data, never by adding decades)."""
    cv = thresholds["climate_views"]
    w = d[(d["year"] >= int(thresholds["analysis_window"]["start_year"]))
          & (d["year"] <= int(thresholds["analysis_window"]["end_year"]))]
    hot = [int(h) for h in cv["month_hot_c"]]
    agg = {"frost": ("f_frost", "sum"), "frost_risk": ("f_frost_risk", "sum"),
           "frost_severe": ("f_frost_severe", "sum"), "tmin_min": ("tmin_adj_c", "min"),
           "tmax_max": ("tmax_adj_c", "max"), "gdd": ("gdd", "sum"), "precip": ("precip_mm", "sum"),
           "heavy": ("f_heavy", "sum"), "et0": ("et0_mm", "sum"), "wind_rec": ("wind_max_ms", "max")}
    agg.update({f"hot_{h}": (f"f_hot_{h}", "sum") for h in hot})
    ym = w.groupby(["zone_id", "cell_id", "year", "month"], sort=True).agg(**agg).reset_index()
    ym["p_minus_et0"] = ym["precip"] - ym["et0"]
    g = ym.groupby(MONTH_KEY, sort=True)
    out = pd.DataFrame({"n_years": g["year"].nunique()})
    for prob, col in (("frost_prob", "frost"), ("frost_risk_prob", "frost_risk"),
                      ("frost_severe_prob", "frost_severe")):
        out[prob] = g[col].apply(ind.event_probability)
    out["mean_frost_days"] = g["frost"].mean()
    out["mean_frost_risk_days"] = g["frost_risk"].mean()
    out["mean_severe_frost_days"] = g["frost_severe"].mean()
    out["record_tmin_c"] = g["tmin_min"].min()
    out["record_tmax_c"] = g["tmax_max"].max()
    out["mean_gdd_base10"] = g["gdd"].mean()
    for h in hot:
        out[f"mean_days_over_{h}c"] = g[f"hot_{h}"].mean()
    out["mean_precip_mm"] = g["precip"].mean()
    out["p20_precip_mm"] = g["precip"].quantile(0.2)
    out["p80_precip_mm"] = g["precip"].quantile(0.8)
    out["mean_heavy_rain_days"] = g["heavy"].mean()
    out["record_wind_kmh"] = g["wind_rec"].max() * 3.6
    out["mean_et0_mm"] = g["et0"].mean()
    out["mean_p_minus_et0_mm"] = g["p_minus_et0"].mean()
    gd = w.groupby(MONTH_KEY, sort=True)          # daily means over every day of the month in the window
    out["mean_tmax_c"] = gd["tmax_adj_c"].mean()
    out["mean_tmin_c"] = gd["tmin_adj_c"].mean()
    out["mean_daily_max_wind_kmh"] = gd["wind_max_ms"].mean() * 3.6
    out["mean_solar_mj_m2_day"] = gd["rad_mj_m2"].mean()
    out["mean_dli_mol_m2_day"] = gd["dli"].mean()
    out = out.reset_index()
    out["n_years"] = out["n_years"].astype("int64")
    out["month"] = out["month"].astype("int64")
    return out[month_cols(thresholds)]


def _q(series_by_cell, q):
    return series_by_cell.quantile(q)


def build_climate_summary(d: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """climate_summary: one row per cell over the whole daily series (raw_period, 1991-2025): frost dates,
    annual rain, heat and wind statistics. Frost dates: last frost before the split month (1-Jul) and first
    frost from it; percentiles over the years that had that frost (n_years_* says how many)."""
    cv = thresholds["climate_views"]
    split = int(cv["frost_season_split_month"])
    key = ["zone_id", "cell_id"]
    yr = d.groupby(key + ["year"], sort=True).agg(
        precip=("precip_mm", "sum"), tmean=("tmean_adj_c", "mean"), gdd=("gdd", "sum"),
        frost=("f_frost", "sum"),
        heavy=("f_heavy", "sum"), very_heavy=("f_very_heavy", "sum"), wind_max=("wind_max_ms", "max"),
        wind_days=("wind_max_ms", "count"), dli=("dli", "mean")).reset_index()
    gy = yr.groupby(key, sort=True)
    out = pd.DataFrame({"years_first": gy["year"].min(), "years_last": gy["year"].max(),
                        "n_years": gy["year"].nunique()})

    fr = d.loc[d["f_frost"] == 1.0, key + ["year", "month", "doy"]]
    spring = fr[fr["month"] < split].groupby(key + ["year"])["doy"].max().rename("spring")
    fall = fr[fr["month"] >= split].groupby(key + ["year"])["doy"].min().rename("fall")
    for name, s in (("last_spring_frost", spring), ("first_fall_frost", fall)):
        gs = s.groupby(level=key)
        for q in (10, 50, 90):
            out[f"{name}_doy_p{q}"] = _q(gs, q / 100.0)
    out["n_years_spring_frost"] = spring.groupby(level=key).size()
    out["n_years_fall_frost"] = fall.groupby(level=key).size()
    free = pd.concat([spring, fall], axis=1, join="inner")
    free = (free["fall"] - free["spring"]).groupby(level=key)
    out["frost_free_days_p10"] = _q(free, 0.1)
    out["frost_free_days_p50"] = _q(free, 0.5)
    out["share_years_without_frost"] = gy["frost"].apply(lambda s: float((s == 0).mean()))

    out["annual_precip_mean_mm"] = gy["precip"].mean()
    out["annual_precip_p20_mm"] = gy["precip"].quantile(0.2)
    out["annual_precip_p80_mm"] = gy["precip"].quantile(0.8)
    out["annual_precip_cv"] = gy["precip"].std(ddof=1) / out["annual_precip_mean_mm"]
    out["precip_trend_mm_per_decade"] = gy.apply(lambda g: ind.trend_per_decade(g["year"], g["precip"]))
    wet = d[d["precip_mm"] >= float(thresholds["dry_day_mm"])]
    out["wet_day_p95_mm"] = wet.groupby(key)["precip_mm"].quantile(0.95)
    out["days_per_year_over_25mm"] = gy["heavy"].mean()
    out["days_per_year_over_50mm"] = gy["very_heavy"].mean()
    mon = d.groupby(key + ["year", "month"])["precip_mm"].sum().groupby(level=key + ["month"]).mean()
    rainy = mon[mon >= float(cv["rainy_month_mm"])].reset_index()
    rainy_by_cell = rainy.groupby(key)["month"].apply(
        lambda m: ",".join(str(int(x)) for x in sorted(m))).to_dict()
    out["rainy_months"] = pd.Series([rainy_by_cell.get(k, "") for k in out.index], index=out.index,
                                    dtype=object)

    out["annual_tmean_c"] = gy["tmean"].mean()
    out["tmean_trend_c_per_decade"] = gy.apply(lambda g: ind.trend_per_decade(g["year"], g["tmean"]))
    by_m = d.groupby(key + ["month"])
    out["hottest_month"] = by_m["tmax_adj_c"].mean().groupby(level=key).idxmax().map(lambda k: k[-1])
    out["annual_gdd_base10"] = gy["gdd"].mean()

    out["windiest_month"] = by_m["wind_max_ms"].mean().groupby(level=key).idxmax().map(lambda k: k[-1])
    valid = yr[yr["wind_days"] >= int(cv["gumbel_min_days"])]
    gv = valid.groupby(key, sort=True)
    out["annual_max_wind_mean_kmh"] = gv["wind_max"].mean() * 3.6
    out["record_wind_kmh"] = d.groupby(key)["wind_max_ms"].max() * 3.6
    periods = [int(p) for p in cv["return_periods"]]
    levels = gv["wind_max"].apply(lambda s: pd.Series(ind.gumbel_return_levels(s.to_numpy(), periods)))
    levels = levels.unstack()
    for p in periods:
        out[f"wind_return_{p}y_kmh"] = levels[p] * 3.6
    out["n_years_wind"] = gv["year"].nunique()
    out["annual_mean_dli_mol_m2_day"] = gy["dli"].mean()

    out = out.reset_index()
    int_cols = ["years_first", "years_last", "n_years", "n_years_spring_frost", "n_years_fall_frost",
                "n_years_wind", "hottest_month", "windiest_month"]
    for c in int_cols:
        out[c] = out[c].fillna(0).astype("int64")
    for c in [c for c in out.columns if "_doy_p" in c]:
        out[c] = out[c].round().astype("Int64")
    for c in ("frost_free_days_p10", "frost_free_days_p50"):
        out[c] = out[c].round().astype("Int64")
    return out[summary_cols(thresholds)]


def build_climate_batched(square_daily: pd.DataFrame, cells: pd.DataFrame, thresholds: dict,
                          batch_size: int = 200, log=None):
    """(climate_month, climate_summary) for all cells, batch_size cells at a time over the full raw_period."""
    cells = cells.sort_values("cell_id").reset_index(drop=True)
    months, summaries = [], []
    for start in range(0, len(cells), batch_size):
        batch = cells.iloc[start:start + batch_size]
        squares = square_daily[square_daily["power_key"].isin(set(batch["power_key"]))]
        per_cell = expand_to_cells(squares, batch)
        d = enrich_daily(per_cell, batch, thresholds)
        months.append(build_climate_month(d, thresholds))
        summaries.append(build_climate_summary(d, thresholds))
        if log:
            log(f"climate views: cells {start + 1}-{start + len(batch)} of {len(cells)}")
    return pd.concat(months, ignore_index=True), pd.concat(summaries, ignore_index=True)


def validate_climate(month: pd.DataFrame, summary: pd.DataFrame, n_cells: int, thresholds: dict) -> list:
    """Shape and invariants of climate_month / climate_summary (the job does not publish if any fails)."""
    errors = []
    for name, df, key, expected in (("climate_month", month, ["cell_id", "month"], n_cells * 12),
                                    ("climate_summary", summary, ["cell_id"], n_cells)):
        if len(df) != expected:
            errors.append(f"{name}: {len(df)} rows, expected {expected}")
        if df.duplicated(key).any():
            errors.append(f"{name}: duplicated keys")
    probs = month[["frost_prob", "frost_risk_prob", "frost_severe_prob"]].to_numpy(dtype="float64")
    if np.nanmin(probs) < 0 or np.nanmax(probs) > 1:
        errors.append("climate_month: probabilities outside [0, 1]")
    if ((month["frost_risk_prob"] < month["frost_prob"]).any()
            or (month["frost_prob"] < month["frost_severe_prob"]).any()):
        errors.append("climate_month: frost_risk >= frost >= severe frost violated")
    hot = [f"mean_days_over_{int(h)}c" for h in thresholds["climate_views"]["month_hot_c"]]
    for a, b in zip(hot, hot[1:]):
        if (month[a] < month[b] - 1e-9).any():
            errors.append(f"climate_month: {a} < {b}")
    if (month["p20_precip_mm"] > month["p80_precip_mm"] + 1e-9).any():
        errors.append("climate_month: p20 > p80")
    for name in ("last_spring_frost", "first_fall_frost"):
        p10, p50, p90 = (summary[f"{name}_doy_p{q}"].astype("float64") for q in (10, 50, 90))
        if ((p10 > p50) | (p50 > p90)).fillna(False).any():
            errors.append(f"climate_summary: {name} percentiles not ordered")
    rl = [f"wind_return_{int(p)}y_kmh" for p in thresholds["climate_views"]["return_periods"]]
    for a, b in zip(rl, rl[1:]):
        if (summary[a] >= summary[b]).fillna(False).any():
            errors.append(f"climate_summary: {a} >= {b}")
    if summary["annual_precip_mean_mm"].isna().any() or summary["annual_tmean_c"].isna().any():
        errors.append("climate_summary: cells without annual rain or temperature")
    return errors
