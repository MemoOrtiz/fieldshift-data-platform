"""silver -> gold pure functions. Must also pass on Python 3.9 + pandas 1.4.2 (Glue Python shell)."""
import numpy as np
import pandas as pd
import pytest
import yaml

from glue.lib import gold, silver
from glue.lib import indicators as ind

with open("config/thresholds.yaml") as _f:
    THR = yaml.safe_load(_f)


@pytest.fixture(scope="module")
def tables():
    dates = pd.date_range("2016-01-01", "2025-12-31", freq="D")
    frames = []
    for cell, shift in (("c1", 0.0), ("c2", -8.0)):   # c2 is a colder (higher) cell
        f = pd.DataFrame({
            "zone_id": "z", "cell_id": cell, "date": dates.date,
            "tmax_adj_c": 28.0 + shift, "tmin_adj_c": 6.0 + shift, "tmean_adj_c": 17.0 + shift,
            "precip_mm": 0.0, "gwetroot_frac": np.linspace(0.2, 0.6, len(dates)), "wind_max_ms": 6.0,
            "temp_adj_applied": True,
        })
        f.loc[(dates.month == 7) & (dates.day == 4), "precip_mm"] = 30.0     # heavy rain every Jul 4
        frames.append(f)
    power = pd.concat(frames, ignore_index=True)
    cells = pd.DataFrame({"zone_id": ["z", "z"], "cell_id": ["c1", "c2"], "lat": [25.5, 25.5]})
    dec = gold.build_indicators_decade(power, cells, THR)
    return dec, gold.build_climatology(dec, THR), gold.build_indicators_year(dec, THR)


def test_indicators_decade(tables):
    dec, _, _ = tables
    assert len(dec) == 2 * 10 * 36 and not dec.duplicated(["cell_id", "year", "decade"]).any()
    c1, c2 = dec[dec.cell_id == "c1"], dec[dec.cell_id == "c2"]
    assert c1["frost_days"].sum() == 0 and c2["frost_days"].sum() == 3653        # tmin = -2 < 0 every day
    assert c2["frost_days_m2"].sum() == 0                                         # -2 is not below -2
    assert str(dec["frost_days"].dtype) == "Int64" and dec["bare_obs"].isna().all()
    assert set(dec["sm_src"]) == {"power_gwetroot"} and set(dec["precip_src"]) == {"power"}
    assert dec.loc[dec.decade == 19, "heavy_rain_days"].eq(1).all() and dec["month"].between(1, 12).all()


def test_climatology(tables):
    _, clim, _ = tables
    assert len(clim) == 72 and (clim["n_years"] == 10).all()
    c2 = clim[clim.cell_id == "c2"].set_index("decade")
    assert (c2["frost_prob"] == 1.0).all() and c2.loc[19, "heavy_rain_prob"] == 1.0
    assert c2.loc[19, "vulnerable"] and "heavy_rain" in c2.loc[19, "vulnerable_reasons"]
    # frost happens in every decade -> never above the cell P75 -> not a reason by itself
    assert not c2["vulnerable_reasons"].str.contains("frost").any()
    assert clim["bare_prob"].isna().all()


def test_indicators_year_and_validation(tables):
    dec, clim, years = tables
    assert len(years) == 20 and years["complete_year"].all() and (years["n_days"] >= 365).all()
    y = years[(years.cell_id == "c1") & (years.year == 2016)].iloc[0]
    assert y.precip_mm == 30.0 and y.heavy_rain_days == 1 and y.tmax_mean == pytest.approx(28.0)
    assert y.source_flags == "precip=power;sm=power_gwetroot;temp=elevation_adjusted"
    assert y.dry_spell_max_d == 185                                # Jan 1 - Jul 3, 2016
    assert not gold.validate_gold(dec, clim, years, 2, THR)
    errors = gold.validate_gold(dec.iloc[:-1], clim, years, 3, THR)
    assert any("indicators_decade" in e for e in errors) and any("climatology_decade" in e for e in errors)


def test_sources():
    src = gold.build_sources("2026-11-14", THR, has_elevation=True)
    assert src["source_id"].is_unique and {"nasa_power", "soilgrids", "copernicus_dem_glo90"} <= set(src.source_id)
    assert src.set_index("source_id").loc["smap_l4", "status"] == "not_used"
    assert src["access_date"].eq("2026-11-14").all()


def test_build_daily():
    dates = pd.date_range("2016-01-01", "2016-01-03", freq="D")
    power = pd.DataFrame({c: 1.0 for c in gold.DAILY_COLS if c != "et0_mm"}, index=range(3))
    power["zone_id"], power["cell_id"], power["date"] = "z", "c1", dates[::-1].date
    power["extra"] = 0
    cells = pd.DataFrame({"cell_id": ["c1"], "lat": [25.5]})
    out = gold.build_daily(power, cells)
    assert list(out.columns) == gold.DAILY_COLS and out["date"].is_monotonic_increasing
    assert (out["et0_mm"] == 0).all()                    # tmax == tmin -> no temperature range -> ET0 = 0
    with pytest.raises(ValueError):
        gold.build_daily(pd.concat([power, power]), cells)
    with pytest.raises(ValueError):
        gold.build_daily(power, pd.DataFrame({"cell_id": ["other"], "lat": [25.5]}))


def long_power(start="1991-01-01"):
    """Synthetic 1991-2025 series for one cell with weather that changes every day."""
    dates = pd.date_range(start, "2025-12-31", freq="D")
    rng = np.random.default_rng(7)
    t = 15 + 10 * np.sin(2 * np.pi * dates.day_of_year.to_numpy() / 365.0)
    return pd.DataFrame({
        "zone_id": "z", "cell_id": "c1", "date": dates.date,
        "tmax_c": t + 8, "tmin_c": t - 8, "tmean_c": t,
        "tmax_adj_c": t + 8 + rng.normal(0, 2, len(dates)), "tmin_adj_c": t - 8 + rng.normal(0, 2, len(dates)),
        "tmean_adj_c": t, "temp_adj_applied": True,
        "precip_mm": np.where(rng.random(len(dates)) < 0.15, rng.gamma(2, 6, len(dates)), 0.0),
        "rad_mj_m2": 20.0, "rh_pct": 40.0, "wind_ms": 3.0, "wind_max_ms": rng.uniform(3, 14, len(dates)),
        "gwetroot_frac": rng.uniform(0.1, 0.6, len(dates)),
    })


def test_long_series_keeps_indicators_in_window():
    """1991-2025 in silver must give exactly the same indicators as the 2016-2025 series alone."""
    cells = pd.DataFrame({"zone_id": ["z"], "cell_id": ["c1"], "lat": [25.5]})
    full = long_power()
    window = full[pd.to_datetime(full["date"]).dt.year >= 2016].reset_index(drop=True)
    dec_full = gold.build_indicators_decade(full, cells, THR)
    dec_win = gold.build_indicators_decade(window, cells, THR)
    assert dec_full["year"].min() == 2016 and len(dec_full) == 10 * 36
    pd.testing.assert_frame_equal(dec_full.reset_index(drop=True), dec_win.reset_index(drop=True))
    first = dec_full[(dec_full.year == 2016) & (dec_full.decade == 1)]
    assert int(first["dry_spell_max_d"].iloc[0]) <= 10       # the spell restarts on Jan 1 of the window

    daily = gold.build_daily(full, cells)
    assert pd.to_datetime(daily["date"]).min() == pd.Timestamp("1991-01-01")
    # daily ET0 summed per decade == ET0 of indicators_decade (no gaps in the synthetic series)
    d = daily.assign(dt=pd.to_datetime(daily["date"]))
    d = d[d["dt"].dt.year >= 2016]
    d["decade"] = ind.decade_of(d["dt"].dt.month.to_numpy(), d["dt"].dt.day.to_numpy())
    sums = d.groupby([d["dt"].dt.year.rename("year"), "decade"])["et0_mm"].sum().reset_index()
    merged = sums.merge(dec_full[["year", "decade", "et0_mm"]], on=["year", "decade"], suffixes=("_d", "_dec"))
    assert len(merged) == 360
    np.testing.assert_allclose(merged["et0_mm_d"], merged["et0_mm_dec"], rtol=1e-12)


# ---------- stage 2 (decision C4): per-square storage must give the same numbers as the per-cell path ----------
def legacy_power_daily(series_by_key, cells, start_year, end_year, lapse_c_per_km=6.5):
    """Verbatim copy of silver.build_power_daily as of commit a51690a (data_version 2026111501)."""
    frames = []
    for key, group in cells.groupby("power_key"):
        s = series_by_key[key]
        s = s[(s["date"].dt.year >= start_year) & (s["date"].dt.year <= end_year)]
        for c in group.itertuples(index=False):
            f = s.copy()
            has_elev = pd.notna(c.cell_elev_m) and pd.notna(c.power_elev_m)
            delta = lapse_c_per_km * (c.cell_elev_m - c.power_elev_m) / 1000.0 if has_elev else 0.0
            f.insert(0, "zone_id", c.zone_id)
            f.insert(1, "cell_id", c.cell_id)
            f["tmax_adj_c"] = f["tmax_c"] - delta
            f["tmin_adj_c"] = f["tmin_c"] - delta
            f["tmean_adj_c"] = f["tmean_c"] - delta
            f["temp_adj_applied"] = bool(has_elev)
            frames.append(f)
    out = pd.concat(frames, ignore_index=True)
    return out.sort_values(["cell_id", "date"]).reset_index(drop=True)


def square_series(seed, start="2013-01-01", end="2025-12-31"):
    """Synthetic POWER square (silver columns) with gaps of 1, 2 and 5 days and a missing rain day."""
    dates = pd.date_range(start, end, freq="D")
    rng = np.random.default_rng(seed)
    t = 14 + 11 * np.sin(2 * np.pi * (dates.day_of_year.to_numpy() - 100) / 365.0) + rng.normal(0, 3, len(dates))
    df = pd.DataFrame({
        "date": dates, "tmax_c": t + rng.uniform(4, 12, len(dates)), "tmin_c": t - rng.uniform(4, 12, len(dates)),
        "tmean_c": t, "precip_mm": np.where(rng.random(len(dates)) < 0.12, rng.gamma(2, 7, len(dates)), 0.0),
        "rad_mj_m2": rng.uniform(10, 30, len(dates)), "rh_pct": rng.uniform(10, 90, len(dates)),
        "wind_ms": rng.uniform(1, 6, len(dates)), "wind_max_ms": rng.uniform(3, 15, len(dates)),
        "gwetroot_frac": rng.uniform(0.1, 0.6, len(dates)),
    })
    for i, n in ((800, 1), (1500, 2), (2600, 5)):
        df.loc[i:i + n - 1, ["tmax_c", "tmin_c", "tmean_c"]] = np.nan
    df.loc[3000, "precip_mm"] = np.nan
    return df


@pytest.fixture(scope="module")
def two_paths():
    series = {"k1": square_series(1), "k2": square_series(2)}
    cells_csv = pd.DataFrame({
        "zone_id": ["za", "za", "zb", "zb", "zb"], "cell_id": ["c1", "c2", "c3", "c4", "c5"],
        "row": [1, 1, 2, 2, 3], "col": [1, 2, 1, 2, 3], "lat": [25.43, 25.51, 27.9, 28.2, 29.7],
        "lon": [-101.0] * 5, "geometry_wkt": ["P"] * 5, "level": ["cell_9km"] * 5, "resolution_m": [9008] * 5,
    })
    cmap = pd.DataFrame({"cell_id": cells_csv["cell_id"], "power_cell_lat": 0.0, "power_cell_lon": 0.0,
                         "power_key": ["k1", "k1", "k1", "k2", "k2"]})
    power_elev = {"k1": 1523.37, "k2": 412.9}
    cell_elev = {"c1": 1789.123456, "c2": 1201.5, "c4": 377.77, "c5": 655.0}   # c3 without DEM
    cells = silver.build_cells(cells_csv, cmap, power_elev, cell_elev, "dem", float(THR["lapse_rate_c_per_km"]))
    legacy_cells = cells.assign(power_elev_m=cells["power_key"].map(power_elev))
    old = legacy_power_daily(series, legacy_cells, 1991, 2025, float(THR["lapse_rate_c_per_km"]))
    square = silver.build_power_square_daily(series, 1991, 2025)
    return series, cells, old, square


def test_expand_to_cells_equals_legacy_per_cell_series(two_paths):
    _, cells, old, square = two_paths
    new = gold.expand_to_cells(square, cells)
    cols = ["zone_id", "cell_id", "date"] + gold.SQUARE_COLS + ["tmax_adj_c", "tmin_adj_c", "tmean_adj_c",
                                                                 "temp_adj_applied"]
    pd.testing.assert_frame_equal(old[cols], new[cols], check_exact=True)
    assert new.loc[new.cell_id == "c3", "temp_adj_applied"].eq(False).all()
    c3 = new[new.cell_id == "c3"]
    assert (c3["tmin_adj_c"].fillna(-1e9) == c3["tmin_c"].fillna(-1e9)).all()        # no DEM -> raw values


@pytest.mark.parametrize("batch_size", [1, 2, 200])
def test_batched_indicators_equal_legacy_path(two_paths, batch_size):
    _, cells, old, square = two_paths
    dec0 = gold.build_indicators_decade(old, cells, THR)
    clim0 = gold.build_climatology(dec0, THR)
    year0 = gold.build_indicators_year(dec0, THR)
    dec, clim, year = gold.build_indicators_batched(square, cells, THR, batch_size=batch_size)
    for a, b, key in ((dec0, dec, ["cell_id", "year", "decade"]), (clim0, clim, ["cell_id", "decade"]),
                      (year0, year, ["cell_id", "year"])):
        a = a.sort_values(key).reset_index(drop=True)
        b = b.sort_values(key).reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b, check_exact=True)
    assert len(dec) == 5 * 10 * 36 and not gold.validate_gold(dec, clim, year, 5, THR)


def test_validate_square_daily(two_paths):
    _, cells, _, square = two_paths
    thr = dict(THR, raw_period={"start": "2013-01-01", "end": "2025-12-31"})
    assert not gold.validate_square_daily(square, cells, thr)
    errors = gold.validate_square_daily(square[square.power_key == "k1"], cells, thr)
    assert any("squares" in e for e in errors) and any("rows, expected" in e for e in errors)
    cold = cells.copy()
    cold.loc[0, "temp_delta_c"] = 40.0           # absurd correction -> tmean_adj below -17.8 C
    assert any("negative ET0" in e for e in gold.validate_square_daily(square, cold, thr))
