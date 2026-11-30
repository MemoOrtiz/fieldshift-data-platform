"""Agro-climatic indicators: pure functions (no I/O), used by the Glue job gold_build.

Runs on Glue Python shell: Python 3.9, pandas 1.4.2, numpy 1.22.3 -> keep syntax and APIs compatible.
Thresholds are design parameters from config/thresholds.yaml (reviewed by SCI), never hard-coded facts.
Time unit: "decade" = 10-day period, 36 per year (days 1-10, 11-20, 21-end of each month).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

GSC = 0.0820  # solar constant, MJ m-2 min-1 (FAO-56)
CORE_COLS = ("tmax_c", "tmin_c", "precip_mm")


# ---------- time ----------
def decade_of(month, day):
    """Decade 1..36 for month (1-12) and day of month; scalars or arrays."""
    m = np.asarray(month)
    d = np.asarray(day)
    return (m - 1) * 3 + np.minimum((d - 1) // 10, 2) + 1


# ---------- temperature ----------
def lapse_adjust(temp_c, cell_elev_m, power_elev_m, lapse_c_per_km=6.5):
    """Temperature moved from the POWER cell elevation to the 9 km cell elevation (an estimate)."""
    return np.asarray(temp_c, dtype="float64") - lapse_c_per_km * (cell_elev_m - power_elev_m) / 1000.0


def count_below(values, threshold):
    """Days strictly below the threshold; NaN days do not count; all-NaN -> NaN."""
    v = np.asarray(values, dtype="float64")
    return float(np.sum(v < threshold)) if np.isfinite(v).any() else np.nan


def count_above(values, threshold):
    """Days strictly above the threshold; NaN days do not count; all-NaN -> NaN."""
    v = np.asarray(values, dtype="float64")
    return float(np.sum(v > threshold)) if np.isfinite(v).any() else np.nan


# ---------- rain ----------
def dry_run_length(precip_mm, dry_day_mm=1.0):
    """For each day, length of the dry spell ending that day (0 if wet or missing). Crosses decades."""
    p = np.asarray(precip_mm, dtype="float64")
    dry = p < dry_day_mm  # NaN -> False: a missing day breaks the spell
    idx = np.arange(len(p))
    last_not_dry = np.maximum.accumulate(np.where(~dry, idx, -1))
    return np.where(dry, idx - last_not_dry, 0)


# ---------- reference evapotranspiration ----------
def extraterrestrial_radiation(lat_deg, doy):
    """Ra in MJ m-2 day-1 (FAO-56 eq. 21, with eq. 23-25)."""
    phi = np.radians(np.asarray(lat_deg, dtype="float64"))
    j = np.asarray(doy, dtype="float64")
    dr = 1.0 + 0.033 * np.cos(2.0 * np.pi * j / 365.0)
    delta = 0.409 * np.sin(2.0 * np.pi * j / 365.0 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1.0, 1.0))
    return (24.0 * 60.0 / np.pi) * GSC * dr * (
        ws * np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.sin(ws)
    )


def et0_hargreaves(tmax_c, tmin_c, tmean_c, ra_mj):
    """ET0 in mm/day, Hargreaves-Samani (FAO-56 eq. 52). NaN if any input is NaN."""
    tmax = np.asarray(tmax_c, dtype="float64")
    tmin = np.asarray(tmin_c, dtype="float64")
    tmean = np.asarray(tmean_c, dtype="float64")
    trange = np.where(np.isnan(tmax - tmin), np.nan, np.maximum(tmax - tmin, 0.0))
    return 0.0023 * 0.408 * np.asarray(ra_mj, dtype="float64") * (tmean + 17.8) * np.sqrt(trange)


# ---------- soil erodibility ----------
USLE_US_TO_SI = 0.1317   # 0.01 (US t ac h)/(ac ft-tonf in) -> t ha h / (ha MJ mm) (Foster et al., 1981)


def usle_k_williams(sand_pct, silt_pct, clay_pct, oc_pct):
    """USLE soil erodibility K (t ha h / (ha MJ mm)), EPIC equation of Williams (1995).

    Formula as in the SWAT+ theoretical documentation, eq. 4:1.1.5-4:1.1.9 (output in US units, then x0.1317).
    sand/silt/clay in %, organic carbon in % (= soc_g_kg / 10). NaN in -> NaN out. An estimate.
    """
    ms = np.asarray(sand_pct, dtype="float64")
    msilt = np.asarray(silt_pct, dtype="float64")
    mc = np.asarray(clay_pct, dtype="float64")
    oc = np.asarray(oc_pct, dtype="float64")
    sn1 = 1.0 - ms / 100.0
    f_csand = 0.2 + 0.3 * np.exp(-0.256 * ms * (1.0 - msilt / 100.0))
    with np.errstate(invalid="ignore", divide="ignore"):
        f_clsi = (msilt / (mc + msilt)) ** 0.3
    f_orgc = 1.0 - 0.25 * oc / (oc + np.exp(3.72 - 2.95 * oc))
    f_hisand = 1.0 - 0.7 * sn1 / (sn1 + np.exp(-5.51 + 22.9 * sn1))
    return f_csand * f_clsi * f_orgc * f_hisand * USLE_US_TO_SI


# ---------- gaps ----------
def interpolate_small_gaps(values, max_gap=2):
    """Linear interpolation of interior gaps of at most max_gap days; longer gaps stay NaN.

    Never use it for rain: rain is not interpolated.
    """
    s = pd.Series(np.asarray(values, dtype="float64"))
    isna = s.isna()
    if not isna.any():
        return s.to_numpy()
    run_id = (isna != isna.shift()).cumsum()
    run_len = isna.groupby(run_id).transform("sum")
    filled = s.interpolate(method="linear", limit_area="inside")
    keep_nan = isna & (run_len > max_gap)
    filled[keep_nan] = np.nan
    return filled.to_numpy()


# ---------- soil moisture ----------
def percentile_in_group(values, groups):
    """Percentile (0-100) of each value among the values of its own group (e.g. same cell and decade).

    Makes SMAP (m3/m3) and POWER GWETROOT (fraction) comparable: only percentiles are ever mixed.
    """
    s = pd.Series(np.asarray(values, dtype="float64"))
    g = pd.Series(np.asarray(groups))
    return (s.groupby(g).rank(pct=True, method="average") * 100.0).to_numpy()


# ---------- one cell: daily -> (year, decade) ----------
def decade_indicators(daily, lat_deg, thresholds):
    """Indicators per (year, decade) for ONE cell.

    daily: DataFrame with `date` plus tmax_c, tmin_c, tmean_c, precip_mm; optional `sm` (soil moisture,
    any unit) and wind_max_ms. Temperatures should already be elevation-adjusted by the caller.
    Missing calendar days are added as NaN. Returns one row per (year, decade) of the years present.
    """
    df = daily.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").drop_duplicates("date").set_index("date")
    full = pd.date_range(f"{df.index.min().year}-01-01", f"{df.index.max().year}-12-31", freq="D")
    df = df.reindex(full)
    for col in ("tmax_c", "tmin_c", "tmean_c", "precip_mm", "sm", "wind_max_ms"):
        if col not in df.columns:
            df[col] = np.nan

    max_gap = int(thresholds.get("max_gap_interp_days", 2))
    raw_null = df[list(CORE_COLS)].isna().any(axis=1)
    for col in ("tmax_c", "tmin_c", "tmean_c", "sm", "wind_max_ms"):
        df[col] = interpolate_small_gaps(df[col].to_numpy(), max_gap)

    df["year"] = df.index.year
    df["decade"] = decade_of(df.index.month, df.index.day)
    ra = extraterrestrial_radiation(lat_deg, df.index.day_of_year.to_numpy())
    df["et0"] = et0_hargreaves(df["tmax_c"], df["tmin_c"], df["tmean_c"], ra)
    df["dry_run"] = dry_run_length(df["precip_mm"].to_numpy(), float(thresholds["dry_day_mm"]))
    df["smp"] = percentile_in_group(df["sm"].to_numpy(), df["decade"].to_numpy())
    df["raw_null"] = raw_null.to_numpy()

    flags = {
        "frost_days": df["tmin_c"] < float(thresholds["frost_c"]),
        "frost_days_m2": df["tmin_c"] < float(thresholds["frost_hard_c"]),
        "frost_risk_days": df["tmin_c"] <= float(thresholds.get("frost_risk_c", 2.0)),
        "heavy_rain_days": df["precip_mm"] > float(thresholds["heavy_rain_mm"]),
        "ws_days": df["smp"] < float(thresholds["water_stress_pctl"]),
        "windy_days": df["wind_max_ms"] > float(thresholds["windy_ms"]),
    }
    for hot in thresholds["hot_c"]:
        flags[f"hot_days_{int(hot)}"] = df["tmax_c"] > float(hot)
    sources = {"frost_days": "tmin_c", "frost_days_m2": "tmin_c", "frost_risk_days": "tmin_c",
               "heavy_rain_days": "precip_mm",
               "ws_days": "smp", "windy_days": "wind_max_ms"}
    for name, flag in flags.items():
        src = df[sources.get(name, "tmax_c")]
        df[name] = flag.astype("float64").where(src.notna())  # NaN day stays NaN, not 0

    g = df.groupby(["year", "decade"])
    out = pd.DataFrame({
        "n_days": g.size(),
        "tmax_mean": g["tmax_c"].mean(),
        "tmin_mean": g["tmin_c"].mean(),
        "precip_mm": g["precip_mm"].sum(min_count=1),
        "et0_mm": g["et0"].sum(min_count=1),
        "dry_spell_max_d": g["dry_run"].max(),
        "smp_mean": g["smp"].mean(),
        "wind_max_ms": g["wind_max_ms"].max(),
        "null_frac": g["raw_null"].mean(),
    })
    for name in flags:
        out[name] = g[name].sum(min_count=1)
    out["p_minus_et0_mm"] = out["precip_mm"] - out["et0_mm"]
    out.loc[g["precip_mm"].count() == 0, "dry_spell_max_d"] = np.nan
    out["complete"] = out["null_frac"] <= float(thresholds["max_null_frac_decade"])
    return out.reset_index()


# ---------- one cell: (year, decade) -> climatology by decade ----------
def event_probability(counts):
    """Fraction of years with at least one event (count >= 1). NaN years are ignored."""
    c = pd.Series(counts, dtype="float64").dropna()
    return float((c >= 1).mean()) if len(c) else np.nan


def climatology(decades, thresholds, start_year=None, end_year=None):
    """Climatology per decade for ONE cell from the output of decade_indicators.

    Only complete decades inside [start_year, end_year] are used. Probability = fraction of years with
    at least one event. Returns 36 rows (or fewer if a decade has no data).
    """
    d = decades[decades["complete"]]
    if start_year is not None:
        d = d[d["year"] >= start_year]
    if end_year is not None:
        d = d[d["year"] <= end_year]
    g = d.groupby("decade")
    out = pd.DataFrame({"n_years": g["year"].nunique()})
    prob_cols = {"frost_prob": "frost_days", "frost_m2_prob": "frost_days_m2",
                 "frost_risk_prob": "frost_risk_days",
                 "heavy_rain_prob": "heavy_rain_days", "ws_prob": "ws_days", "windy_prob": "windy_days"}
    for hot in thresholds["hot_c"]:
        prob_cols[f"hot_prob_{int(hot)}"] = f"hot_days_{int(hot)}"
    if "bare_obs" in d.columns:
        prob_cols["bare_prob"] = "bare_obs"
    for prob, col in prob_cols.items():
        out[prob] = g[col].apply(event_probability)
    for col, name in (("precip_mm", "precip"), ("smp_mean", "smp")):
        for q in (10, 50, 90):
            out[f"{name}_p{q}"] = g[col].quantile(q / 100.0)
    out["et0_p50"] = g["et0_mm"].quantile(0.5)
    out = out.reset_index()
    flags = vulnerable_flags(out, thresholds)
    out["vulnerable"] = flags["vulnerable"].to_numpy()
    out["vulnerable_reasons"] = flags["vulnerable_reasons"].to_numpy()
    return out


def vulnerable_flags(clim, thresholds):
    """A decade is vulnerable if some risk probability is above the cell's own percentile (default P75)
    AND at least `min_prob` (default 0.2). The floor avoids flagging risks that are actually rare.
    """
    cfg = thresholds.get("vulnerable", {})
    pct = float(cfg.get("percentile", 75))
    floor = float(cfg.get("min_prob", 0.2))
    hot = int(cfg.get("hot_c", 35))
    risks = {"frost": clim.get("frost_prob"), "heat": clim.get(f"hot_prob_{hot}"),
             "water_stress": clim.get("ws_prob"), "heavy_rain": clim.get("heavy_rain_prob")}
    if "bare_prob" in clim.columns:
        risks["bare_soil_x_heavy_rain"] = clim["bare_prob"] * clim["heavy_rain_prob"]
    reasons = [[] for _ in range(len(clim))]
    for name, series in risks.items():
        if series is None or series.notna().sum() == 0:
            continue
        cut = np.nanpercentile(series.to_numpy(dtype="float64"), pct)
        hit = ((series > cut) & (series >= floor)).to_numpy()
        for i in np.flatnonzero(hit):
            reasons[i].append(name)
    return pd.DataFrame({"vulnerable": [len(r) > 0 for r in reasons],
                         "vulnerable_reasons": [",".join(r) for r in reasons]}, index=clim.index)


# ---------- climate summaries for v_cell_month / v_cell_climate_summary ----------
EULER_GAMMA = 0.5772156649015329


def gdd_daily(tmean_c, base_c=10.0, cap_c=30.0):
    """Growing degree days of each day: min(Tmean, cap) - base, never negative. NaN stays NaN."""
    t = np.minimum(np.asarray(tmean_c, dtype="float64"), cap_c)
    out = t - base_c
    return np.where(np.isnan(out), np.nan, np.maximum(out, 0.0))


def dli_mol_m2_day(rad_mj_m2_day, par_fraction=0.48, mol_per_mj=4.57):
    """Daily light integral (PAR, mol/m2/day) from global radiation (MJ/m2/day)."""
    return np.asarray(rad_mj_m2_day, dtype="float64") * par_fraction * mol_per_mj


def gumbel_return_levels(annual_maxima, periods=(10, 25, 50)):
    """Gumbel (EV1) return levels by the method of moments: beta = sqrt(6) s / pi, mu = mean - 0.5772 beta,
    x_T = mu - beta ln(-ln(1 - 1/T)). s = sample std (ddof=1). Needs >= 2 finite maxima, else NaN."""
    x = np.asarray(annual_maxima, dtype="float64")
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return {int(p): np.nan for p in periods}
    beta = np.sqrt(6.0) * x.std(ddof=1) / np.pi
    mu = x.mean() - EULER_GAMMA * beta
    return {int(p): float(mu - beta * np.log(-np.log(1.0 - 1.0 / p))) for p in periods}


def trend_per_decade(years, values):
    """Least-squares slope of values against year, times 10 (units per decade). NaN if < 2 points."""
    y = np.asarray(years, dtype="float64")
    v = np.asarray(values, dtype="float64")
    ok = np.isfinite(y) & np.isfinite(v)
    if ok.sum() < 2 or np.ptp(y[ok]) == 0:
        return np.nan
    return float(np.polyfit(y[ok], v[ok], 1)[0] * 10.0)
