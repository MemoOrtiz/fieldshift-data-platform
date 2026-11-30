"""v_cell_daily (SQL) == Python reference (gold.build_daily on expand_to_cells), run with DuckDB.

Athena runs Trino (Java math); DuckDB runs C math. The SQL keeps numpy's operation order and DOUBLE literals,
so the only possible difference is the last bit of sin/cos/tan/acos in each engine. The test therefore asserts:
adjusted temperatures bit-identical, et0_mm within 1e-12 relative (and reports how many are bit-identical).
Needs duckdb in the venv (test-only dependency, not used by the pipeline).
"""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from glue.lib import gold, silver

duckdb = pytest.importorskip("duckdb")

VIEW = Path("athena/views/v_cell_daily.sql").read_text()
THR = yaml.safe_load(Path("config/thresholds.yaml").read_text())
# columns of v_cell_daily in data_version 2026111501 (must not change: the API depends on them)
V1_COLUMNS = ["cell_id", "zone_id", "date", "tmax_c", "tmin_c", "tmean_c", "tmax_adj_c", "tmin_adj_c",
              "tmean_adj_c", "temp_adj_applied", "precip_mm", "rad_mj_m2", "rh_pct", "wind_ms", "wind_max_ms",
              "gwetroot_frac", "et0_mm"]


def synthetic():
    dates = pd.date_range("2015-01-01", "2025-12-31", freq="D")   # includes leap years 2016, 2020, 2024
    rng = np.random.default_rng(11)
    frames = []
    for key in ("k1", "k2"):
        t = 15 + 11 * np.sin(2 * np.pi * dates.day_of_year.to_numpy() / 365.0) + rng.normal(0, 3, len(dates))
        f = pd.DataFrame({"date": dates, "tmax_c": t + rng.uniform(0, 14, len(dates)),
                          "tmin_c": t - rng.uniform(0, 14, len(dates)), "tmean_c": t,
                          "precip_mm": rng.gamma(1, 3, len(dates)), "rad_mj_m2": 20.0, "rh_pct": 40.0,
                          "wind_ms": 3.0, "wind_max_ms": 9.0, "gwetroot_frac": 0.3})
        f.loc[100, ["tmax_c", "tmin_c", "tmean_c"]] = np.nan             # missing day -> NULL ET0
        f.loc[200, "tmax_c"] = f.loc[200, "tmin_c"] - 0.5                 # tmax < tmin -> range clipped to 0
        frames.append(f)
    square = silver.build_power_square_daily(dict(zip(("k1", "k2"), frames)), 2015, 2025)
    cells_csv = pd.DataFrame({
        "zone_id": ["a", "a", "b", "b"], "cell_id": ["c1", "c2", "c3", "c4"], "row": [1, 1, 2, 2],
        "col": [1, 2, 1, 2], "lat": [24.587, 25.459113, 27.0, 29.861], "lon": [-101.0] * 4,
        "geometry_wkt": ["P"] * 4, "level": ["cell_9km"] * 4, "resolution_m": [9008] * 4})
    cmap = pd.DataFrame({"cell_id": cells_csv["cell_id"], "power_cell_lat": 0.0, "power_cell_lon": 0.0,
                         "power_key": ["k1", "k1", "k2", "k2"]})
    cells = silver.build_cells(cells_csv, cmap, {"k1": 1610.25, "k2": 380.0},
                               {"c1": 2210.75, "c3": 512.3, "c4": 260.0}, "dem", 6.5)    # c2 without DEM
    return square, cells


@pytest.fixture(scope="module")
def both():
    square, cells = synthetic()
    con = duckdb.connect()
    con.execute("CREATE SCHEMA fieldshift_gold")
    sq = square.assign(date=square["date"].dt.date, data_version="v2")
    stale = sq.assign(data_version="old", tmax_c=99.0)                   # another version must be ignored
    con.register("sq_df", pd.concat([sq, stale], ignore_index=True))
    con.register("cells_df", pd.concat([cells.assign(data_version="v2"),
                                        cells.assign(data_version="old", temp_delta_c=50.0)]))
    con.execute("CREATE TABLE fieldshift_gold.power_square_daily AS SELECT * EXCLUDE (date), "
                "CAST(date AS DATE) AS date FROM sq_df")
    con.execute("CREATE TABLE fieldshift_gold.cells AS SELECT * FROM cells_df")
    con.execute(VIEW.replace("{data_version}", "v2"))
    sql = con.execute("SELECT * FROM fieldshift_gold.v_cell_daily ORDER BY cell_id, date").df()
    py = gold.build_daily(gold.expand_to_cells(square, cells), cells)
    return sql, py


def test_same_columns_and_rows(both):
    sql, py = both
    assert V1_COLUMNS == ["cell_id", "zone_id"] + [c for c in gold.DAILY_COLS if c not in ("cell_id", "zone_id")]
    # the view also returns data_version (just before et0_mm, as the live view the API used)
    assert list(sql.columns) == V1_COLUMNS[:-1] + ["data_version", V1_COLUMNS[-1]]
    assert (sql["data_version"] == "v2").all()
    assert len(sql) == len(py) == 4 * len(pd.date_range("2015-01-01", "2025-12-31"))
    assert (sql["cell_id"].to_numpy() == py["cell_id"].to_numpy()).all()
    assert (pd.to_datetime(sql["date"]).to_numpy() == pd.to_datetime(py["date"]).to_numpy()).all()


def test_adjusted_temperatures_bit_identical(both):
    sql, py = both
    for col in ("tmax_c", "tmin_c", "tmean_c", "tmax_adj_c", "tmin_adj_c", "tmean_adj_c", "precip_mm"):
        np.testing.assert_array_equal(sql[col].to_numpy(dtype="float64"), py[col].to_numpy(dtype="float64"))
    assert sql["temp_adj_applied"].tolist() == py["temp_adj_applied"].tolist()
    assert not sql.loc[sql.cell_id == "c2", "temp_adj_applied"].any()


def test_et0_sql_equals_python(both):
    sql, py = both
    a, b = sql["et0_mm"].to_numpy(dtype="float64"), py["et0_mm"].to_numpy(dtype="float64")
    assert np.array_equal(np.isnan(a), np.isnan(b)) and np.isnan(a).sum() == 4      # day 100, 4 cells
    ok = ~np.isnan(a)
    np.testing.assert_allclose(a[ok], b[ok], rtol=1e-12, atol=0)
    clipped = (sql["tmax_adj_c"] < sql["tmin_adj_c"]).to_numpy()
    assert clipped.sum() == 4 and (a[clipped] == 0).all()                            # day 200
    identical = float((a[ok] == b[ok]).mean())
    print(f"et0_mm bit-identical in {identical:.4%} of {ok.sum()} rows; "
          f"max rel diff {np.max(np.abs(a[ok] - b[ok]) / np.maximum(np.abs(b[ok]), 1e-300)):.2e}")
    assert (a[ok] >= 0).all()
