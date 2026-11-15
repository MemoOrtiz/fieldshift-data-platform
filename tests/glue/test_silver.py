"""raw -> silver pure functions. Must also pass on Python 3.9 + pandas 1.4.2 (Glue Python shell)."""
import numpy as np
import pandas as pd
import pytest

from glue.lib import silver


def power_response(days=("20151231", "20160101", "20160102"), elev=1500.0, **override):
    params = {p: {d: 1.0 for d in days} for p in silver.POWER_COLUMNS}
    params["T2M_MAX"] = {d: 25.0 for d in days}
    params["T2M_MIN"] = {d: 5.0 for d in days}
    params["T2M"] = {d: 15.0 for d in days}
    params.update(override)
    return {"geometry": {"coordinates": [-101.25, 25.5, elev]}, "properties": {"parameter": params}}


def test_power_json_to_daily_fill_and_names():
    data = power_response(PRECTOTCORR={"20151231": -999.0, "20160101": 3.5, "20160102": 0.0})
    df = silver.power_json_to_daily(data)
    assert list(df.columns) == ["date"] + list(silver.POWER_COLUMNS.values())
    assert np.isnan(df.loc[0, "precip_mm"]) and df.loc[1, "precip_mm"] == 3.5
    assert df["date"].tolist() == list(pd.to_datetime(["2015-12-31", "2016-01-01", "2016-01-02"]))
    assert silver.power_elevation(data) == 1500.0
    with pytest.raises(ValueError):
        silver.power_json_to_daily({"properties": {"parameter": {"T2M": {}}}})


def test_build_power_square_daily_window():
    series = {"k2": silver.power_json_to_daily(power_response()), "k1": silver.power_json_to_daily(power_response())}
    out = silver.build_power_square_daily(series, 2016, 2025)
    assert len(out) == 4 and out["date"].min() == pd.Timestamp("2016-01-01")      # 2015 dropped, 2 squares
    assert out["power_key"].tolist() == ["k1", "k1", "k2", "k2"] and "cell_id" not in out.columns
    assert out["tmin_c"].iloc[0] == 5.0
    assert not silver.check_unique(out, ["power_key", "date"], "power_square_daily")


def test_build_cells_and_zones():
    cells_csv = pd.DataFrame({"zone_id": ["z", "z", "y"], "cell_id": ["c1", "c2", "c3"], "row": [1, 1, 2],
                              "col": [1, 2, 3], "lat": [25.0, 25.0, 26.0], "lon": [-101.0, -100.9, -100.0],
                              "geometry_wkt": ["P"] * 3, "level": ["cell_9km"] * 3, "resolution_m": [9008] * 3})
    cmap = pd.DataFrame({"cell_id": ["c1", "c2", "c3"], "power_cell_lat": [25.0, 25.0, 26.0],
                         "power_cell_lon": [-101.25, -101.25, -100.0], "power_key": ["k1", "k1", "k2"]})
    cells = silver.build_cells(cells_csv, cmap, {"k1": 1500.0, "k2": 300.0})
    assert cells["climate_shared_by_n_cells"].tolist() == [2, 2, 1]
    assert cells["power_elev_m"].tolist() == [1500.0, 1500.0, 300.0] and cells["cell_elev_m"].isna().all()
    with_elev = silver.build_cells(cells_csv, cmap, {"k1": 1500.0, "k2": 300.0}, {"c1": 1800.0}, "dem")
    assert with_elev["cell_elev_m"].tolist()[0] == 1800.0 and with_elev["cell_elev_m"].isna().sum() == 2
    assert with_elev["cell_elev_source"].iloc[0] == "dem" and with_elev["cell_elev_source"].isna().sum() == 2
    # elevation correction: 6.5 C/km x (1800 - 1500) m = 1.95 C to subtract; 0 and not applied without DEM
    assert with_elev["temp_delta_c"].tolist() == [6.5 * (1800.0 - 1500.0) / 1000.0, 0.0, 0.0]
    assert with_elev["temp_adj_applied"].tolist() == [True, False, False]
    assert with_elev["lapse_c_per_km"].eq(6.5).all() and cells["temp_delta_c"].eq(0.0).all()
    zones = silver.build_zones([{"zone_id": "z", "name": "Z", "state": "Coahuila", "municipalities": ["A", "B"],
                                 "bbox": [-102, 25, -101, 26]}], cells)
    assert zones.loc[0, "n_cells"] == 2 and zones.loc[0, "municipalities"] == "A, B"


@pytest.mark.parametrize("sand, clay, silt, expected", [
    (90, 5, 5, "sand"), (82, 6, 12, "loamy sand"), (65, 10, 25, "sandy loam"), (40, 20, 40, "loam"),
    (20, 15, 65, "silt loam"), (5, 5, 90, "silt"), (60, 25, 15, "sandy clay loam"),
    (33, 33, 34, "clay loam"), (10, 33, 57, "silty clay loam"), (50, 40, 10, "sandy clay"),
    (5, 45, 50, "silty clay"), (20, 60, 20, "clay"),
])
def test_usda_texture_class(sand, clay, silt, expected):
    assert silver.usda_texture_class(sand, clay, silt) == expected


def soil_zonal(n_valid=1000):
    native = {"clay": 250, "sand": 400, "silt": 350, "soc": 150, "nitrogen": 120, "cec": 180,
              "phh2o": 79, "bdod": 140, "wv0033": 280, "wv1500": 150}
    rows = []
    for var, value in native.items():
        for depth in silver.SOIL_DEPTHS:
            for stat, factor in (("mean", 1.0), ("Q0.05", 0.9), ("Q0.95", 1.1)):
                rows.append({"zone_id": "z", "cell_id": "c1", "variable": var, "depth": depth, "stat": stat,
                             "value_mean": value * factor, "n_valid": n_valid, "n_pixels": 1280})
    return pd.DataFrame(rows)


def test_build_soil_units_and_derived():
    soil = silver.build_soil(soil_zonal())
    assert len(soil) == 3 and soil["depth_cm"].tolist() == ["0-5", "5-15", "15-30"]
    r = soil.iloc[0]
    assert (r.clay_pct, r.sand_pct, r.silt_pct) == (25.0, 40.0, 35.0)
    assert r.ph == pytest.approx(7.9) and r.soc_g_kg == 15.0 and r.nitrogen_g_kg == pytest.approx(1.2)
    assert r.cec_cmol_kg == 18.0 and r.bdod_kg_dm3 == pytest.approx(1.4)
    assert r.om_pct_est == pytest.approx(15.0 * 1.724 / 10) and r.texture_class == "loam"
    assert r.clay_pct_p05 == pytest.approx(22.5) and r.clay_pct_p95 == pytest.approx(27.5)
    assert r.valid_pixel_pct == pytest.approx(78.125) and bool(r.low_coverage)
    assert r.wv0033_m3m3 == pytest.approx(0.28) and r.wv1500_m3m3 == pytest.approx(0.15)
    assert r.awc_mm_per_m == pytest.approx(130.0) and r.wv0033_m3m3_p95 == pytest.approx(0.308)
    assert 0.01 < r.k_factor < 0.07
    assert not silver.validate_soil(soil, 1)
    dry = soil.copy()
    dry.loc[0, "awc_mm_per_m"] = -5.0
    assert any("awc_mm_per_m" in e for e in silver.validate_soil(dry, 1))


def test_validations_catch_problems():
    soil = silver.build_soil(soil_zonal())
    soil.loc[0, "ph"] = 11.0
    soil.loc[1, "sand_pct"] = 80.0
    errors = silver.validate_soil(pd.concat([soil, soil.iloc[[0]]]), 1)
    assert any("duplicated" in e for e in errors) and any("soil.ph" in e for e in errors)
    assert any("95-105" in e for e in errors) and any("rows, expected" in e for e in errors)

    days = [d.strftime("%Y%m%d") for d in pd.date_range("2016-01-01", "2016-12-31")]
    series = {"k": silver.power_json_to_daily(power_response(days=days))}
    good = silver.build_power_square_daily(series, 2016, 2016)
    assert not silver.validate_power_square_daily(good, {"k"}, 2016, 2016)
    bad = good.copy()
    bad.loc[0, "tmax_c"] = 0.0          # below tmin
    bad.loc[1, "precip_mm"] = -999.0    # fill value left
    errors = silver.validate_power_square_daily(bad.iloc[:-40], {"k"}, 2016, 2016)
    assert any("tmax < tmin" in e for e in errors) and any("fill values" in e for e in errors)
    assert any("squares x" in e for e in errors) and any("precip_mm" in e for e in errors)
    errors = silver.validate_power_square_daily(good, {"k", "other"}, 2016, 2016)
    assert any("missing ['other']" in e for e in errors)


def test_build_and_validate_terrain():
    cells = pd.DataFrame({"zone_id": ["z", "z"], "cell_id": ["c1", "c2"]})
    raw = pd.DataFrame({
        "cell_id": ["c2", "c1"], "elev_mean_m": [100.0, 1800.0], "elev_min_m": [90.0, 1700.0],
        "elev_max_m": [110.0, 2100.0], "elev_std_m": [5.0, 60.0], "slope_mean_pct": [0.5, 12.0],
        "slope_p90_pct": [1.0, 30.0], "aspect_dominant": [None, "N"], "aspect_dominant_share": [np.nan, 0.4],
        "cold_air_pooling_share": [0.0, 0.02], "n_pixels": [10500, 10480], "source_id": "copernicus_dem_glo90",
    })
    out = silver.build_terrain(raw, cells)
    assert list(out["cell_id"]) == ["c1", "c2"] and out.loc[0, "zone_id"] == "z"
    assert not silver.validate_terrain(out, 2)
    bad = out.copy()
    bad.loc[0, "aspect_dominant"] = "W"
    bad.loc[1, "cold_air_pooling_share"] = 1.5
    errors = silver.validate_terrain(bad, 3)
    assert len(errors) == 3
