"""Pure parts of the ingest handlers (no network, no AWS)."""
import numpy as np
import pytest
from rasterio.transform import from_origin

from ingest.common import grid
from ingest.common.power_grid import power_cell, power_key
from ingest.handlers import power, soil


@pytest.mark.parametrize(
    "lat, lon, expected",
    [
        (25.5, -101.25, (25.5, -101.25)),
        (25.26, -101.55, (25.5, -101.25)),   # same cell (checked against the live API)
        (25.24, -101.25, (25.0, -101.25)),   # crosses lat 25.25
        (25.5, -100.92, (25.5, -100.625)),   # crosses lon -100.9375
        (25.5, -101.58, (25.5, -101.875)),   # crosses lon -101.5625
    ],
)
def test_power_cell(lat, lon, expected):
    assert power_cell(lat, lon) == expected


def test_power_key_and_cell_map():
    assert power_key(25.5, -101.25) == "lat+025.500_lon-0101.250"
    cmap = power.cell_map([{"zone_id": "z", "cell_id": "c1", "lat": 25.3, "lon": -101.3},
                           {"zone_id": "z", "cell_id": "c2", "lat": 25.6, "lon": -101.0}])
    assert {m["power_key"] for m in cmap} == {"lat+025.500_lon-0101.250"}


def test_power_check_response_rejects_unit_change():
    ok = {"parameters": {k: {"units": u} for k, u in power.EXPECTED_UNITS.items()},
          "header": {"fill_value": -999.0, "time_standard": "UTC"}}
    power.check_response(ok)
    bad = {**ok, "header": {"fill_value": -999.0, "time_standard": "LST"}}
    with pytest.raises(ValueError):
        power.check_response(bad)


def test_soil_pixel_cells_match_grid():
    lon, lat = -100.8, 28.3
    x, y = soil._ll_to_igh.transform(lon, lat)
    tr = from_origin(x - 125, y + 125, 250, 250)   # pixel (0,0) centered on the point
    codes = soil.pixel_cells(tr, (4, 4))
    row, col = grid.cell_of(lon, lat)
    assert codes[0, 0] == row * grid.N_COLS + col


def test_soil_zonal_stats_ignores_nodata_and_keeps_empty_cells():
    values = np.array([[100, 200, 0], [300, 0, 0]])
    codes = np.array([[1, 1, 1], [1, 2, 3]])
    out = soil.zonal_stats(values, codes, {1: "A", 2: "B", 9: "Z"}).set_index("cell_id")
    assert out.loc["A", "value_mean"] == 200 and out.loc["A", "n_valid"] == 3 and out.loc["A", "n_pixels"] == 4
    assert np.isnan(out.loc["B", "value_mean"]) and out.loc["B", "n_valid"] == 0 and out.loc["B", "n_pixels"] == 1
    assert out.loc["Z", "n_pixels"] == 0


def test_soil_igh_bbox_contains_corners():
    box = soil.igh_bbox(-101.1, 28.05, -100.5, 28.65)
    for lon, lat in [(-101.1, 28.05), (-100.5, 28.65), (-100.8, 28.3)]:
        x, y = soil._ll_to_igh.transform(lon, lat)
        assert box[0] <= x <= box[2] and box[1] <= y <= box[3]


def test_appeears_pending_and_files_to_download():
    from ingest.handlers import appeears_poll as ap

    reg = {"tasks": {"a": {"status": "done", "downloaded": True}, "b": {"status": "processing"},
                     "c": {"status": "error"}, "d": {}}}
    assert ap.pending_tasks(reg) == ["b", "d"]
    bundle = [{"file_id": "1", "file_name": "x.csv", "file_size": 10},
              {"file_id": "2", "file_name": "sub/y.nc", "file_size": 20},
              {"file_id": "3", "file_name": "z.json", "file_size": 5}]
    existing = {"raw/appeears/t/x.csv": 10, "raw/appeears/t/sub/y.nc": 7}
    todo = ap.files_to_download(bundle, "raw/appeears/t", existing)
    assert [f["key"] for f in todo] == ["raw/appeears/t/sub/y.nc", "raw/appeears/t/z.json"]


def test_elevation_tiles_and_stats():
    import pandas as pd
    from rasterio.transform import from_origin

    from ingest.handlers import elevation as ev

    assert ev.tile_name(25, -102) == "Copernicus_DSM_COG_30_N25_00_W102_00_DEM"
    row, col = grid.cell_of(-101.0, 25.5)
    lon, lat = grid.cell_center(row, col)
    cell = {"row": row, "col": col}
    assert (25, -102) in ev.tiles_for_cells([cell]) or (25, -101) in ev.tiles_for_cells([cell])
    tr = from_origin(lon - 0.001, lat + 0.001, 0.001, 0.001)   # 2x2 pixels around the centroid
    codes = ev.pixel_cells(tr, (2, 2))
    assert (codes == row * grid.N_COLS + col).all()
    a = ev.cell_sums(np.array([[100.0, 200.0], [np.nan, 300.0]]), codes, {int(codes[0, 0])})
    b = ev.cell_sums(np.array([[400.0, 400.0], [400.0, 400.0]]), codes, {int(codes[0, 0])})
    out = ev.combine([a, b])
    assert out["n_pixels"].iloc[0] == 7 and out["elev_mean_m"].iloc[0] == pytest.approx(2200 / 7)
    assert out["elev_min_m"].iloc[0] == 100 and out["elev_max_m"].iloc[0] == 400
    assert isinstance(out, pd.DataFrame)
