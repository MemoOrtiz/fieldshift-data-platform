"""1-degree processing blocks for the raster sources (SoilGrids, DEM terrain).

A 9 km cell belongs to exactly ONE block: the 1 x 1 degree box that contains its centroid. The raster read for
a block covers the full polygons of its cells plus a pad, so every pixel of every cell is seen (cells near a
block edge spill into the neighbor box; that is fine because pixels are kept only for the block's own cells).
Block id: "N25_W102" = lat in [25, 26), lon in [-102, -101).

Run `python -m ingest.common.blocks` to print the block ids of data/cells.csv (for the stage-4 invocations).
"""
from __future__ import annotations

import math

from ingest.common import grid


def block_id(lat: float, lon: float) -> str:
    la, lo = math.floor(lat), math.floor(lon)
    return f"{'N' if la >= 0 else 'S'}{abs(la):02d}_{'E' if lo >= 0 else 'W'}{abs(lo):03d}"


def cells_by_block(cells: list[dict]) -> dict[str, list[dict]]:
    """{block_id: cells whose centroid falls in it}, sorted by block id."""
    out: dict[str, list[dict]] = {}
    for c in cells:
        out.setdefault(block_id(c["lat"], c["lon"]), []).append(c)
    return dict(sorted(out.items()))


def cells_of_block(cells: list[dict], block: str) -> list[dict]:
    found = cells_by_block(cells).get(block)
    if not found:
        raise ValueError(f"unknown or empty block {block}")
    return found


def cells_bbox(cells: list[dict], pad: float) -> tuple[float, float, float, float]:
    """(lon_min, lat_min, lon_max, lat_max) of the cell polygons, plus pad degrees."""
    lons, lats = [], []
    for c in cells:
        ring = grid.cell_polygon(c["row"], c["col"])
        lons += [p[0] for p in ring]
        lats += [p[1] for p in ring]
    return min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad


if __name__ == "__main__":
    from ingest.common.cells import load_cells

    for b, cs in cells_by_block(load_cells()).items():
        print(b, len(cs))
