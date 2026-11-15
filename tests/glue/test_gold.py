"""silver -> gold pure functions. Must also pass on Python 3.9 + pandas 1.4.2 (Glue Python shell)."""
import numpy as np
import pandas as pd
import pytest
import yaml

from glue.lib import gold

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
    assert src.set_index("source_id").loc["smap_l4", "status"] == "pending"
    assert src["access_date"].eq("2026-11-14").all()


def test_build_daily():
    dates = pd.date_range("2016-01-01", "2016-01-03", freq="D")
    power = pd.DataFrame({c: 1.0 for c in gold.DAILY_COLS}, index=range(3))
    power["zone_id"], power["cell_id"], power["date"] = "z", "c1", dates[::-1].date
    power["extra"] = 0
    out = gold.build_daily(power)
    assert list(out.columns) == gold.DAILY_COLS and out["date"].is_monotonic_increasing
    with pytest.raises(ValueError):
        gold.build_daily(pd.concat([power, power]))
