import math
from pathlib import Path

import pytest
import yaml

from ingest.common import grid

ZONES = yaml.safe_load(Path("config/zones.yaml").read_text())["zones"]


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
    for c in grid.cells_for_zones(ZONES):
        assert grid.cell_of(c["lon"], c["lat"]) == (c["row"], c["col"])


def test_zone_cells():
    cells = grid.cells_for_zones(ZONES)
    ids = [c["cell_id"] for c in cells]
    assert len(ids) == len(set(ids))
    assert 100 <= len(cells) <= 200
    by_zone = {z["zone_id"]: 0 for z in ZONES}
    for c in cells:
        by_zone[c["zone_id"]] += 1
    assert all(n >= 10 for n in by_zone.values()), by_zone


def test_saltillo_in_sureste():
    row, col = grid.cell_of(-101.0, 25.42)
    cells = {c["cell_id"]: c["zone_id"] for c in grid.cells_for_zones(ZONES)}
    assert cells[grid.cell_id(row, col)] == "coah-sureste"
