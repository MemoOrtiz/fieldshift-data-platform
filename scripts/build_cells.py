"""Build data/cells.csv, data/points.csv (AppEEARS point upload) and data/cells.geojson from config/zones.yaml."""
import csv
import json
from collections import Counter
from pathlib import Path

import yaml

from ingest.common import grid

zones = yaml.safe_load(Path("config/zones.yaml").read_text())["zones"]
cells = grid.cells_for_zones(zones)
out = Path("data")
out.mkdir(exist_ok=True)

with open(out / "cells.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(cells[0]))
    w.writeheader()
    w.writerows(cells)

with open(out / "points.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["ID", "Latitude", "Longitude"])
    w.writerows([c["cell_id"], c["lat"], c["lon"]] for c in cells)

features = [
    {
        "type": "Feature",
        "properties": {"cell_id": c["cell_id"], "zone_id": c["zone_id"]},
        "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in grid.cell_polygon(c["row"], c["col"])]]},
    }
    for c in cells
]
(out / "cells.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}))

print(len(cells), "cells", dict(Counter(c["zone_id"] for c in cells)))
