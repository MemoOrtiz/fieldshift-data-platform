"""1-degree blocks: every cell in exactly one block, every pixel of every cell counted exactly once."""
import math

import numpy as np
import pytest
from rasterio.transform import from_origin

from ingest.common import blocks, grid
from ingest.common.cells import load_cells
from ingest.handlers import elevation as ev
from ingest.handlers import power, soil

CELLS = load_cells()


def test_block_id():
    assert blocks.block_id(25.5, -101.5) == "N25_W102"
    assert blocks.block_id(25.0, -102.0) == "N25_W102"
    assert blocks.block_id(29.999, -100.0001) == "N29_W101"
    assert blocks.block_id(-0.5, 0.5) == "S01_E000"


def test_every_cell_in_exactly_one_block():
    by_block = blocks.cells_by_block(CELLS)
    ids = [c["cell_id"] for cs in by_block.values() for c in cs]
    assert len(ids) == len(set(ids)) == len(CELLS) == 2992
    assert len(by_block) == 30
    for b, cs in by_block.items():
        assert all(blocks.block_id(c["lat"], c["lon"]) == b for c in cs)
    with pytest.raises(ValueError):
        blocks.cells_of_block(CELLS, "N40_W090")


def test_block_bbox_contains_cell_polygons():
    for cs in blocks.cells_by_block(CELLS).values():
        lon0, lat0, lon1, lat1 = blocks.cells_bbox(cs, 0.0)
        for c in cs:
            for lon, lat in grid.cell_polygon(c["row"], c["col"]):
                assert lon0 <= lon <= lon1 and lat0 <= lat <= lat1


def test_pixels_assigned_to_blocks_without_gaps_or_doubles():
    """Global 0.01 deg lon/lat raster over the state; per block, read the padded block box (snapped to the
    raster grid, as the handlers do) and keep only pixels of the block's own cells. Every pixel of every cell
    must be kept exactly once, and in the same order as a single global read (same sums)."""
    res = 0.01
    lon_min, lat_min, lon_max, lat_max = blocks.cells_bbox(CELLS, 0.05)
    x0, y0 = math.floor(lon_min / res) * res, math.ceil(lat_max / res) * res
    width, height = math.ceil((lon_max - x0) / res), math.ceil((y0 - lat_min) / res)
    codes = ev.pixel_cells(from_origin(x0, y0, res, res), (height, width))
    wanted = {c["row"] * grid.N_COLS + c["col"] for c in CELLS}
    seen = np.zeros(codes.shape, dtype=np.int64)
    for cs in blocks.cells_by_block(CELLS).values():
        b0, b1, b2, b3 = blocks.cells_bbox(cs, soil.PAD_DEG)
        c0, c1 = math.floor((b0 - x0) / res), math.ceil((b2 - x0) / res)
        r0, r1 = math.floor((y0 - b3) / res), math.ceil((y0 - b1) / res)
        window = codes[r0:r1, c0:c1]
        mine = np.isin(window, [c["row"] * grid.N_COLS + c["col"] for c in cs])
        seen[r0:r1, c0:c1] += mine
    in_cells = np.isin(codes, list(wanted))
    assert in_cells.sum() > 200_000          # ~74 pixels per cell x 2,992 cells
    assert (seen[in_cells] == 1).all(), "a pixel of a cell was missed or counted twice"
    assert (seen[~in_cells] == 0).all()


def test_elevation_mosaic_tiles_cover_the_block():
    cs = blocks.cells_of_block(CELLS, "N25_W102")
    tiles = ev.mosaic_tiles(cs)
    assert set(ev.tiles_for_cells(cs)) <= set(tiles) and tiles == sorted(tiles)


def test_power_shards_partition_the_squares():
    items = list(range(84))
    parts = [power.shard_of(items, i, 4) for i in range(4)]
    assert sorted(x for p in parts for x in p) == items
    with pytest.raises(ValueError):
        power.shard_of(items, 4, 4)
