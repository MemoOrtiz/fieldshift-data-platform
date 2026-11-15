"""Terrain per cell: synthetic DEMs with a known answer (no network, no AWS)."""
import numpy as np
import pandas as pd
import pytest

from ingest.common import terrain

PARAMS = {"aspect_min_slope_pct": 2, "pool_window_m": 1000, "pool_depth_m": 15, "pool_max_slope_pct": 3}
RES = 3 / 3600  # Copernicus GLO-90 pixel, degrees


def plane(rows=40, cols=40, south_m=0.0, east_m=0.0, lat=25.5):
    """DEM that rises south_m per meter toward the south and east_m per meter toward the east."""
    dy, dx = terrain.pixel_size_m(RES, np.full(rows, lat))
    r, c = np.indices((rows, cols))
    return south_m * r * dy + east_m * c * dx[:, None], np.full(rows, lat)


def test_slope_of_inclined_plane_is_exact():
    dem, lat = plane(south_m=0.05, east_m=0.0)          # 5 % rising southward
    px = terrain.terrain_pixels(dem, RES, lat, PARAMS)
    np.testing.assert_allclose(px["slope_pct"], 5.0, rtol=1e-9)
    dem, lat = plane(south_m=0.03, east_m=0.04)         # 3-4-5 triangle
    px = terrain.terrain_pixels(dem, RES, lat, PARAMS)
    np.testing.assert_allclose(px["slope_pct"], 5.0, rtol=1e-9)


@pytest.mark.parametrize("south_m, east_m, expected", [
    (0.05, 0.0, "N"),     # rises to the south -> faces north
    (-0.05, 0.0, "S"),
    (0.0, 0.05, "O"),     # rises to the east -> faces west
    (0.0, -0.05, "E"),
    (-0.05, -0.05, "SE"),
])
def test_aspect_of_known_planes(south_m, east_m, expected):
    dem, lat = plane(south_m=south_m, east_m=east_m)
    px = terrain.terrain_pixels(dem, RES, lat, PARAMS)
    assert {terrain.SECTORS[s] for s in np.unique(px["sector"])} == {expected}


def test_flat_has_no_aspect_and_no_pool():
    dem = np.full((30, 30), 1500.0)
    px = terrain.terrain_pixels(dem, RES, np.full(30, 25.5), PARAMS)
    assert (px["slope_pct"] == 0).all() and (px["sector"] == -1).all() and not px["cold_pool"].any()


def test_box_mean_ignores_nan_and_truncates_edges():
    a = np.arange(9, dtype="float64").reshape(3, 3)
    m = terrain.box_mean(a, 1)
    assert m[1, 1] == pytest.approx(4.0) and m[0, 0] == pytest.approx((0 + 1 + 3 + 4) / 4)
    a[1, 1] = np.nan
    assert terrain.box_mean(a, 1)[1, 1] == pytest.approx((36 - 4) / 8)


def test_cold_pool_detects_a_flat_hollow():
    dem = np.full((41, 41), 1500.0)
    dem[18:23, 18:23] = 1470.0                            # flat floor 30 m below the surroundings
    px = terrain.terrain_pixels(dem, RES, np.full(41, 25.5), PARAMS)
    assert px["cold_pool"][20, 20] and px["cold_pool"][19:22, 19:22].all()
    assert not px["cold_pool"][:10].any()


def test_aggregate_terrain():
    px = pd.DataFrame({
        "code": [1, 1, 1, 1, 2, 2],
        "elev": [100.0, 110.0, 120.0, np.nan, 50.0, 50.0],
        "slope_pct": [1.0, 5.0, 9.0, 3.0, 0.0, 0.0],
        "sector": [-1, 4, 4, 2, -1, -1],
        "cold_pool": [True, False, False, False, False, False],
    })
    out = terrain.aggregate_terrain(px)
    c1 = out.loc[1]
    assert c1.elev_mean_m == 110.0 and c1.elev_min_m == 100.0 and c1.elev_max_m == 120.0 and c1.n_pixels == 3
    assert c1.slope_mean_pct == 5.0 and c1.aspect_dominant == "S" and c1.aspect_dominant_share == 1.0
    assert c1.cold_air_pooling_share == pytest.approx(1 / 3)
    assert pd.isna(out.loc[2, "aspect_dominant"]) and out.loc[2, "slope_p90_pct"] == 0.0
