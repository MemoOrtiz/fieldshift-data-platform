import math
from pathlib import Path

import pytest
import yaml

from ingest.common import grid

CONFIG = yaml.safe_load(Path("config/zones.yaml").read_text())
ZONES = CONFIG["zones"]
CELLS = grid.cells_for_config(CONFIG)
OLD_CELLS = Path(__file__).parent / "cells_136.csv"  # frozen list of the 136 cells of data version 2026111501


def test_grid_extent_matches_nsidc():
    # the grid spans the whole globe in x: N_COLS * RES = 2 * |X0|
    assert math.isclose(grid.N_COLS * grid.RES_M, -2 * grid.X0, rel_tol=1e-9)
    assert math.isclose(grid.N_ROWS * grid.RES_M, 2 * grid.Y0, rel_tol=1e-9)


@pytest.mark.parametrize(
    "lon,lat,expected",
    [
        # global corners and the equator/prime-meridian crossing are fixed by the grid definition
        (-179.999, 85.04, (0, 0)),
        (0.0001, -0.0001, (812, 1928)),
        (-0.0001, 0.0001, (811, 1927)),
    ],
)
def test_known_points(lon, lat, expected):
    assert grid.cell_of(lon, lat) == expected


def test_centroid_roundtrip():
    for c in CELLS:
        assert grid.cell_of(c["lon"], c["lat"]) == (c["row"], c["col"])


def test_every_cell_in_exactly_one_zone():
    ids = [c["cell_id"] for c in CELLS]
    assert len(ids) == len(set(ids))
    zone_ids = {z["zone_id"] for z in ZONES}
    assert len(zone_ids) == len(ZONES) == 5
    assert all(c["zone_id"] in zone_ids for c in CELLS)
    # reference list is independent of the assignment code: bbox cells of the state
    ref = {c["cell_id"] for c in grid.cells_in_bbox(*CONFIG["state"]["bbox"])}
    assert set(ids) == ref


def test_zone_rectangles_tile_the_state_without_overlap():
    # grid of probe points over the state bbox: each point lies in exactly one zone bbox ([min, max) intervals)
    lon0, lat0, lon1, lat1 = CONFIG["state"]["bbox"]
    for i in range(80):
        for j in range(80):
            lon = lon0 + (lon1 - lon0) * (i + 0.5) / 80
            lat = lat0 + (lat1 - lat0) * (j + 0.5) / 80
            n = sum(z["bbox"][0] <= lon < z["bbox"][2] and z["bbox"][1] <= lat < z["bbox"][3] for z in ZONES)
            assert n == 1, (lon, lat, n)


def test_counts():
    by_zone = {}
    for c in CELLS:
        by_zone[c["zone_id"]] = by_zone.get(c["zone_id"], 0) + 1
    assert by_zone == {"coah-sureste": 621, "coah-laguna": 391, "coah-centro": 1260,
                       "coah-carbonifera": 336, "coah-norte": 384}
    assert len(CELLS) == 2992  # ~3,000 expected for ~151,500 km2 plus the bbox margin


def test_state_bbox_covers_inegi_extremes():
    lon0, lat0, lon1, lat1 = CONFIG["state"]["bbox"]
    assert lon0 <= -103.9667 and lon1 >= -99.85 and lat0 <= 24.55 and lat1 >= 29.8833


def test_assign_zone_nearest_fallback():
    # a point outside every rectangle goes to the nearest one (north of the state, over coah-norte)
    assert grid.assign_zone(-100.5, 30.5, ZONES) == "coah-norte"
    assert grid.assign_zone(-104.5, 25.0, ZONES) == "coah-laguna"


def test_136_original_cells_kept_with_same_zone():
    import csv
    old = {r["cell_id"]: r for r in csv.DictReader(OLD_CELLS.open())}
    assert len(old) == 136
    new = {c["cell_id"]: c for c in CELLS}
    assert set(old) <= set(new)
    for cid, r in old.items():
        assert (new[cid]["row"], new[cid]["col"]) == (int(r["row"]), int(r["col"]))
        assert new[cid]["zone_id"] == r["zone_id"], cid
        assert new[cid]["lat"] == float(r["lat"]) and new[cid]["lon"] == float(r["lon"])


def test_known_cells_zone():
    zone = {c["cell_id"]: c["zone_id"] for c in CELLS}
    assert zone["E9_r0465_c0843"] == "coah-sureste"  # Derramadero
    assert zone["E9_r0463_c0847"] == "coah-sureste"  # Arteaga
    assert zone[grid.cell_id(*grid.cell_of(-101.0, 25.42))] == "coah-sureste"  # Saltillo
    assert zone[grid.cell_id(*grid.cell_of(-103.43, 25.54))] == "coah-laguna"  # Torreon
    assert zone[grid.cell_id(*grid.cell_of(-101.12, 27.93))] == "coah-carbonifera"  # Sabinas
    assert zone[grid.cell_id(*grid.cell_of(-100.52, 28.70))] == "coah-norte"  # Piedras Negras
    assert zone[grid.cell_id(*grid.cell_of(-102.07, 26.99))] == "coah-centro"  # Cuatro Cienegas
