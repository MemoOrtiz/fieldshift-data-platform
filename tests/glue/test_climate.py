"""gold v2.1: climate_month / climate_summary and the new indicator columns. Python 3.9 + pandas 1.4.2 too."""
import numpy as np
import pandas as pd
import pytest
import yaml

from glue.lib import gold
from glue.lib import indicators as ind

with open("config/thresholds.yaml") as _f:
    THR = yaml.safe_load(_f)


# ---------- pure functions ----------
def test_gdd_daily_caps_and_floors():
    out = ind.gdd_daily([5.0, 15.0, 35.0, np.nan], 10.0, 30.0)
    np.testing.assert_allclose(out[:3], [0.0, 5.0, 20.0])
    assert np.isnan(out[3])


def test_dli():
    assert ind.dli_mol_m2_day(10.0) == pytest.approx(10.0 * 0.48 * 4.57)


def test_gumbel_by_hand():
    x = [10.0, 12.0, 14.0]                                  # mean 12, sample std 2
    beta = np.sqrt(6.0) * 2.0 / np.pi
    mu = 12.0 - 0.5772156649015329 * beta
    levels = ind.gumbel_return_levels(x, (10, 25, 50))
    assert levels[10] == pytest.approx(mu - beta * np.log(-np.log(1 - 1 / 10)))
    assert levels[10] < levels[25] < levels[50]
    assert np.isnan(ind.gumbel_return_levels([5.0], (10,))[10])


def test_trend_per_decade():
    years = np.arange(1991, 2026)
    assert ind.trend_per_decade(years, 2.0 * years + 3) == pytest.approx(20.0)
    assert np.isnan(ind.trend_per_decade([2000], [1.0]))


# ---------- synthetic cells with known answers ----------
def square(key, july_rain):
    """1991-2025 square. Every year: frost (-1 C) on Mar 10, frost risk (+1.5 C) on Apr 1, severe frost (-3 C)
    on Nov 20; rain `july_rain` mm on Jul 4; hot July (Tmax 39 C); one windy day per year rising with the year."""
    dates = pd.date_range("1991-01-01", "2025-12-31", freq="D")
    df = pd.DataFrame({"power_key": key, "date": dates.date, "tmax_c": 25.0, "tmin_c": 8.0, "tmean_c": 16.0,
                       "precip_mm": 0.0, "rad_mj_m2": 20.0, "rh_pct": 40.0, "wind_ms": 3.0, "wind_max_ms": 5.0,
                       "gwetroot_frac": 0.3})
    md = (dates.month, dates.day)
    df.loc[(md[0] == 3) & (md[1] == 10), "tmin_c"] = -1.0
    df.loc[(md[0] == 4) & (md[1] == 1), "tmin_c"] = 1.5
    df.loc[(md[0] == 11) & (md[1] == 20), "tmin_c"] = -3.0
    df.loc[(md[0] == 7) & (md[1] == 4), "precip_mm"] = july_rain
    df.loc[md[0] == 7, "tmax_c"] = 39.0
    windy = (md[0] == 2) & (md[1] == 1)
    df.loc[windy, "wind_max_ms"] = 10.0 + 0.1 * (dates.year[windy] - 1991)
    return df


@pytest.fixture(scope="module")
def climate():
    sq = pd.concat([square("k1", 30.0), square("k2", 60.0)], ignore_index=True)
    cells = pd.DataFrame({"zone_id": ["z", "z"], "cell_id": ["c1", "c2"], "power_key": ["k1", "k2"],
                          "temp_delta_c": [0.0, 0.0], "temp_adj_applied": [True, True], "lat": [25.5, 27.0]})
    month, summary = gold.build_climate_batched(sq, cells, THR, batch_size=1)
    return sq, cells, month, summary


def test_month_shape_and_events(climate):
    _, _, month, _ = climate
    assert list(month.columns) == gold.month_cols(THR) and len(month) == 24
    m = month[month.cell_id == "c1"].set_index("month")
    assert (m["n_years"] == 10).all()                               # analysis_window 2016-2025
    assert m.loc[3, "frost_prob"] == 1.0 and m.loc[3, "mean_frost_days"] == 1.0
    assert m.loc[4, "frost_prob"] == 0.0 and m.loc[4, "frost_risk_prob"] == 1.0
    assert m.loc[3, "mean_frost_risk_days"] == 1.0 and m.loc[4, "mean_frost_risk_days"] == 1.0
    assert m.loc[11, "frost_severe_prob"] == 1.0 and m.loc[3, "frost_severe_prob"] == 0.0
    assert m.loc[3, "record_tmin_c"] == -1.0 and m.loc[7, "record_tmax_c"] == 39.0
    assert m.loc[7, "mean_days_over_38c"] == 31.0 and m.loc[7, "mean_days_over_40c"] == 0.0
    assert m.loc[7, "mean_precip_mm"] == 30.0 and m.loc[7, "mean_heavy_rain_days"] == 1.0
    assert m.loc[1, "mean_gdd_base10"] == pytest.approx(31 * 6.0)           # Tmean 16 -> 6 GDD per day
    assert m.loc[1, "mean_dli_mol_m2_day"] == pytest.approx(20.0 * 0.48 * 4.57)
    assert m.loc[2, "record_wind_kmh"] == pytest.approx((10.0 + 0.1 * 34) * 3.6)
    assert not gold.validate_climate(month, climate[3], 2, THR)


def test_month_et0_equals_daily_formula(climate):
    sq, cells, month, _ = climate
    d = gold.enrich_daily(gold.expand_to_cells(sq, cells), cells, THR)
    d = d[(d.cell_id == "c1") & (d.year >= 2016) & (d.month == 1)]
    expected = d.groupby("year")["et0_mm"].sum().mean()
    got = month[(month.cell_id == "c1") & (month.month == 1)]["mean_et0_mm"].iloc[0]
    assert got == pytest.approx(expected, rel=1e-12)


def test_summary_known_values(climate):
    _, _, _, summary = climate
    assert list(summary.columns) == gold.summary_cols(THR) and len(summary) == 2
    s1 = summary.set_index("cell_id").loc["c1"]
    assert (s1.years_first, s1.years_last, s1.n_years) == (1991, 2025, 35)
    assert s1.last_spring_frost_doy_p10 == 69 and s1.last_spring_frost_doy_p90 == 70    # Mar 10 (leap: 70)
    assert s1.first_fall_frost_doy_p50 in (324, 325)                                     # Nov 20
    assert s1.n_years_spring_frost == 35 and s1.n_years_fall_frost == 35
    assert s1.frost_free_days_p50 == 255 and s1.share_years_without_frost == 0.0
    assert s1.annual_precip_mean_mm == 30.0 and s1.annual_precip_cv == 0.0
    assert s1.precip_trend_mm_per_decade == pytest.approx(0.0, abs=1e-9)
    assert s1.days_per_year_over_25mm == 1.0 and s1.days_per_year_over_50mm == 0.0
    assert s1.rainy_months == "" and s1.hottest_month == 7 and s1.windiest_month == 2
    s2 = summary.set_index("cell_id").loc["c2"]
    assert s2.rainy_months == "7" and s2.days_per_year_over_50mm == 1.0 and s2.wet_day_p95_mm == 60.0
    maxima = 10.0 + 0.1 * np.arange(35)
    expected = ind.gumbel_return_levels(maxima, (10, 25, 50))
    assert s1.wind_return_50y_kmh == pytest.approx(expected[50] * 3.6)
    assert s1.n_years_wind == 35 and s1.record_wind_kmh == pytest.approx(maxima.max() * 3.6)


def test_batch_size_does_not_change_results(climate):
    sq, cells, month, summary = climate
    m2, s2 = gold.build_climate_batched(sq, cells, THR, batch_size=200)
    pd.testing.assert_frame_equal(month, m2, check_exact=True)
    pd.testing.assert_frame_equal(summary, s2, check_exact=True)


def test_validate_climate_catches_problems(climate):
    _, _, month, summary = climate
    bad = month.copy()
    bad.loc[0, "frost_risk_prob"] = -0.5
    errors = gold.validate_climate(bad, summary.iloc[:1], 2, THR)
    assert any("probabilities" in e for e in errors) and any("climate_summary" in e for e in errors)


def test_new_indicator_columns_are_consistent():
    dates = pd.date_range("2016-01-01", "2025-12-31", freq="D")
    tmin = np.where(dates.month == 1, 1.0, 5.0)                    # +1 C every January day: risk, not frost
    power = pd.DataFrame({"zone_id": "z", "cell_id": "c1", "date": dates.date, "tmax_adj_c": 41.0,
                          "tmin_adj_c": tmin, "tmean_adj_c": 20.0, "precip_mm": 0.0,
                          "gwetroot_frac": 0.3, "wind_max_ms": 5.0, "temp_adj_applied": True})
    cells = pd.DataFrame({"zone_id": ["z"], "cell_id": ["c1"], "lat": [25.5]})
    dec = gold.build_indicators_decade(power, cells, THR)
    clim = gold.build_climatology(dec, THR)
    years = gold.build_indicators_year(dec, THR)
    assert dec.columns[-1] == "frost_risk_days" and str(dec["frost_risk_days"].dtype) == "Int64"
    assert (dec["frost_risk_days"] >= dec["frost_days"]).all() and dec["frost_days"].sum() == 0
    assert (years["frost_risk_days"] == 31).all() and (years["hot_days_40"] >= 365).all()
    jan = clim[clim.month == 1]
    assert (jan["frost_risk_prob"] == 1.0).all() and (clim.loc[clim.month == 2, "frost_risk_prob"] == 0).all()
    assert (clim["hot_prob_40"] == 1.0).all() and not gold.validate_gold(dec, clim, years, 1, THR)


def view_columns(name):
    with open(f"athena/views/{name}.sql") as f:
        sql = f.read()
    body = sql.split("SELECT", 1)[1].split("FROM fieldshift_gold.", 1)[0]
    return [c.strip() for c in body.split(",") if c.strip()]


def test_views_only_select_existing_columns(climate):
    _, _, month, summary = climate
    dates = pd.date_range("2016-01-01", "2025-12-31", freq="D")
    power = pd.DataFrame({"zone_id": "z", "cell_id": "c1", "date": dates.date, "tmax_adj_c": 30.0,
                          "tmin_adj_c": 5.0, "tmean_adj_c": 18.0, "precip_mm": 1.0, "gwetroot_frac": 0.3,
                          "wind_max_ms": 5.0, "temp_adj_applied": True})
    dec = gold.build_indicators_decade(power, pd.DataFrame({"zone_id": ["z"], "cell_id": ["c1"], "lat": [25.5]}),
                                       THR)
    tables = {"v_cell_indicators": dec, "v_cell_profile": gold.build_climatology(dec, THR),
              "v_cell_year": gold.build_indicators_year(dec, THR), "v_cell_month": month,
              "v_cell_climate_summary": summary}
    for name, table in tables.items():
        # data_version is the partition column that gold_build.write() adds when saving each table
        missing = set(view_columns(name)) - set(table.columns) - {"data_version"}
        assert not missing, (name, missing)
    assert view_columns("v_cell_month")[:3] == ["cell_id", "zone_id", "month"]
