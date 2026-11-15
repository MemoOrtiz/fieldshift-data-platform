"""Indicators on synthetic series. Must also pass on Python 3.9 + pandas 1.4.2 (Glue Python shell)."""
import numpy as np
import pandas as pd
import pytest
import yaml

from glue.lib import indicators as ind

with open("config/thresholds.yaml") as _f:
    THR = yaml.safe_load(_f)


def daily(start="2016-01-01", end="2017-12-31", **cols):
    dates = pd.date_range(start, end, freq="D")
    base = {"date": dates, "tmax_c": 25.0, "tmin_c": 10.0, "tmean_c": 17.5, "precip_mm": 0.0,
            "sm": np.linspace(0.1, 0.3, len(dates)), "wind_max_ms": 5.0}
    base.update(cols)
    return pd.DataFrame(base)


def test_decade_of():
    assert ind.decade_of(1, 1) == 1 and ind.decade_of(1, 10) == 1 and ind.decade_of(1, 11) == 2
    assert ind.decade_of(1, 31) == 3 and ind.decade_of(2, 29) == 6 and ind.decade_of(12, 31) == 36
    assert list(ind.decade_of(np.array([3, 12]), np.array([21, 20]))) == [9, 35]


def test_ra_matches_fao56_example_8():
    # FAO-56 example 8: 20 deg S, 3 September (J = 246) -> Ra = 32.2 MJ m-2 day-1
    assert ind.extraterrestrial_radiation(-20.0, 246) == pytest.approx(32.2, abs=0.05)


def test_et0_hargreaves():
    et0 = ind.et0_hargreaves(30.0, 15.0, 22.5, 32.2)
    assert et0 == pytest.approx(0.0023 * 0.408 * 32.2 * 40.3 * np.sqrt(15.0), rel=1e-9)
    assert 4.5 < et0 < 5.0
    assert ind.et0_hargreaves(10.0, 12.0, 11.0, 30.0) == 0.0          # inverted range -> 0, not NaN
    assert np.isnan(ind.et0_hargreaves(np.nan, 12.0, 11.0, 30.0))


def test_lapse_adjust():
    # cell 500 m above the POWER cell -> 3.25 C colder at 6.5 C/km
    assert ind.lapse_adjust(10.0, 2000.0, 1500.0, 6.5) == pytest.approx(6.75)
    assert ind.lapse_adjust(10.0, 1000.0, 1500.0, 6.5) == pytest.approx(13.25)


def test_counts_ignore_nan():
    assert ind.count_below([-1.0, 0.0, np.nan, -3.0], 0.0) == 2
    assert ind.count_above([36.0, 35.0, np.nan], 35.0) == 1
    assert np.isnan(ind.count_below([np.nan, np.nan], 0.0))


def test_dry_run_length_crosses_and_breaks():
    p = [5.0, 0.0, 0.5, 0.0, np.nan, 0.0, 0.0, 2.0]
    assert list(ind.dry_run_length(p, 1.0)) == [0, 1, 2, 3, 0, 1, 2, 0]


def test_interpolate_small_gaps_only():
    v = [1.0, np.nan, np.nan, 4.0, np.nan, np.nan, np.nan, 8.0, np.nan]
    out = ind.interpolate_small_gaps(v, 2)
    assert out[1] == pytest.approx(2.0) and out[2] == pytest.approx(3.0)
    assert np.isnan(out[4:7]).all() and np.isnan(out[8])   # long gap and trailing gap stay NaN


def test_percentile_in_group():
    out = ind.percentile_in_group([1, 2, 3, 4, 10, 20], ["a", "a", "a", "a", "b", "b"])
    assert list(out) == [25.0, 50.0, 75.0, 100.0, 50.0, 100.0]


def test_decade_indicators_shape_and_events():
    df = daily()
    dates = df["date"]
    df.loc[dates.isin(pd.to_datetime(["2016-01-05", "2016-01-06"])), "tmin_c"] = [-1.0, -3.0]
    df.loc[dates == "2016-07-15", "tmax_c"] = 36.0
    df.loc[dates == "2016-08-25", "precip_mm"] = 40.0
    df.loc[dates == "2016-03-03", "wind_max_ms"] = 12.0
    out = ind.decade_indicators(df, 25.5, THR).set_index(["year", "decade"])

    assert len(out) == 72 and out["complete"].all()
    assert out.loc[(2016, 1), "frost_days"] == 2 and out.loc[(2016, 1), "frost_days_m2"] == 1
    assert out.loc[(2016, 2), "frost_days"] == 0
    d = ind.decade_of(7, 15)
    assert [out.loc[(2016, d), f"hot_days_{h}"] for h in (30, 32, 35, 38)] == [1, 1, 1, 0]
    assert out.loc[(2016, 24), "heavy_rain_days"] == 1 and out.loc[(2016, 24), "precip_mm"] == 40.0
    assert out.loc[(2016, 7), "windy_days"] == 1 and out.loc[(2016, 7), "wind_max_ms"] == 12.0
    assert out.loc[(2016, 3), "n_days"] == 11 and out.loc[(2016, 6), "n_days"] == 9   # Jan 21-31, Feb 21-29
    # dry spell crosses decades: 237 dry days from Jan 1 to Aug 24, 2016
    assert out.loc[(2016, 24), "dry_spell_max_d"] == 237
    assert out.loc[(2016, 25), "dry_spell_max_d"] == 16   # Aug 26 - Sep 10: the spell keeps counting
    assert (out["et0_mm"] > 0).all()
    assert out.loc[(2016, 1), "p_minus_et0_mm"] == pytest.approx(-out.loc[(2016, 1), "et0_mm"])


def test_decade_indicators_incomplete_and_missing_days():
    df = daily()
    gap = (df["date"] >= "2016-05-01") & (df["date"] <= "2016-05-06")       # 6 of 10 days missing
    df = df[~gap]                                                             # rows absent, not NaN
    df.loc[df["date"] == "2016-06-02", "tmax_c"] = np.nan                     # 1-day gap -> interpolated
    out = ind.decade_indicators(df, 25.5, THR).set_index(["year", "decade"])
    assert not out.loc[(2016, 13), "complete"] and out.loc[(2016, 13), "null_frac"] == pytest.approx(0.6)
    assert out.loc[(2016, 16), "complete"] and out.loc[(2016, 16), "tmax_mean"] == pytest.approx(25.0)
    assert out.loc[(2016, 13), "n_days"] == 10


def test_water_stress_days_from_percentile():
    # soil moisture rises steadily -> within each decade the first year is the driest
    out = ind.decade_indicators(daily(end="2025-12-31"), 25.5, THR)
    by_year = out.groupby("year")["ws_days"].sum()
    assert by_year.loc[2016] > 0 and by_year.loc[2025] == 0
    assert out["smp_mean"].between(0, 100).all()


def test_no_soil_moisture_gives_nan_not_zero():
    out = ind.decade_indicators(daily().drop(columns=["sm"]), 25.5, THR)
    assert out["ws_days"].isna().all() and out["smp_mean"].isna().all()


def test_event_probability():
    assert ind.event_probability([0, 2, 1, 0, np.nan]) == 0.5
    assert np.isnan(ind.event_probability([np.nan]))


def test_climatology_probabilities_and_vulnerable_floor():
    df = daily(end="2025-12-31")
    years = df["date"].dt.year
    jan5 = (df["date"].dt.month == 1) & (df["date"].dt.day == 5)
    df.loc[jan5 & (years <= 2018), "tmin_c"] = -2.5                 # frost in 3 of 10 years, decade 1
    feb5 = (df["date"].dt.month == 2) & (df["date"].dt.day == 5)
    df.loc[feb5 & (years == 2020), "tmin_c"] = -0.5                 # frost in 1 of 10 years, decade 4
    dec = ind.decade_indicators(df, 25.5, THR)
    clim = ind.climatology(dec, THR, 2016, 2025).set_index("decade")

    assert len(clim) == 36 and (clim["n_years"] == 10).all()
    assert clim.loc[1, "frost_prob"] == pytest.approx(0.3) and clim.loc[1, "frost_m2_prob"] == pytest.approx(0.3)
    assert clim.loc[4, "frost_prob"] == pytest.approx(0.1) and clim.loc[4, "frost_m2_prob"] == 0.0
    assert clim.loc[1, "vulnerable"] and "frost" in clim.loc[1, "vulnerable_reasons"]
    # 0.1 is above the cell P75 (0) but below the 0.2 floor -> frost is not a reason there
    assert "frost" not in clim.loc[4, "vulnerable_reasons"]
    assert clim.loc[1, "precip_p50"] == 0.0 and clim["et0_p50"].gt(0).all()


def test_climatology_window_and_incomplete_decades():
    df = daily(end="2025-12-31")
    df.loc[(df["date"] >= "2016-01-01") & (df["date"] <= "2016-01-08"), "precip_mm"] = np.nan
    dec = ind.decade_indicators(df, 25.5, THR)
    clim = ind.climatology(dec, THR, 2016, 2025).set_index("decade")
    assert clim.loc[1, "n_years"] == 9 and clim.loc[2, "n_years"] == 10
    assert ind.climatology(dec, THR, 2020, 2025)["n_years"].max() == 6


def test_usle_k_williams_hand_computed():
    # loam 40 % sand, 40 % silt, 20 % clay, 1 % organic carbon; terms computed by hand (SWAT+ eq. 4:1.1.6-9):
    # f_csand 0.200644, f_cl-si 0.885413, f_orgc 0.920880, f_hisand 0.999888 -> 0.163584 US -> x0.1317
    k = ind.usle_k_williams(40.0, 40.0, 20.0, 1.0)
    assert float(k) == pytest.approx(0.163584 * 0.1317, rel=1e-4)


def test_usle_k_williams_behaviour():
    silty = ind.usle_k_williams(10.0, 70.0, 20.0, 1.0)
    sandy = ind.usle_k_williams(90.0, 5.0, 5.0, 1.0)
    clayey = ind.usle_k_williams(20.0, 20.0, 60.0, 1.0)
    assert silty > clayey and silty > sandy                      # silt soils are the most erodible
    assert ind.usle_k_williams(40, 40, 20, 3.0) < ind.usle_k_williams(40, 40, 20, 0.5)   # carbon protects
    assert np.isnan(ind.usle_k_williams(np.nan, 40, 20, 1.0))
