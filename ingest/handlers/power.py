"""ingest_power: NASA POWER daily point API -> raw/power/ (one call per POWER cell, cached).

Event (all optional): {"zones": ["coah-norte"], "start": "19910101", "end": "20251231", "force": false,
                       "shard": 0, "n_shards": 4}
All POWER cells (~55 km squares) that contain a 9 km cell centroid of data/cells.csv: 84 for Coahuila. A call
takes ~5-10 s + PAUSE_S, so the whole grid in one invocation can hit the 15 min Lambda limit: split it with
shard / n_shards (square i goes to shard i % n_shards). Squares already in raw (any ingest_date) are skipped,
so re-running a shard resumes it.
Output:
  raw/power/ingest_date=YYYY-MM-DD/{power_key}.json     response as-is
  raw/power/ingest_date=YYYY-MM-DD/{power_key}.request.json
  raw/power/cell_map.csv   cell_id -> power cell (rewritten each run)
  raw/cells/cells.csv      copy of the cell list for Glue
"""
from __future__ import annotations

import csv
import io
import json
import time

import requests

from ingest.common import s3io
from ingest.common.cells import CELLS_CSV, load_cells
from ingest.common.power_grid import power_cell, power_key

URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
PARAMETERS = "T2M_MAX,T2M_MIN,T2M,PRECTOTCORR,GWETROOT,ALLSKY_SFC_SW_DWN,RH2M,WS2M,WS10M_MAX"
EXPECTED_UNITS = {
    "T2M_MAX": "C", "T2M_MIN": "C", "T2M": "C", "PRECTOTCORR": "mm/day", "GWETROOT": "1",
    "ALLSKY_SFC_SW_DWN": "MJ/m^2/day", "RH2M": "%", "WS2M": "m/s", "WS10M_MAX": "m/s",
}
PAUSE_S = 2.0


def cell_map(cells: list[dict]) -> list[dict]:
    out = []
    for c in cells:
        plat, plon = power_cell(c["lat"], c["lon"])
        out.append({"zone_id": c["zone_id"], "cell_id": c["cell_id"], "power_cell_lat": plat,
                    "power_cell_lon": plon, "power_key": power_key(plat, plon)})
    return out


def check_response(data: dict) -> None:
    """Fail loudly if POWER changes units, fill value or time standard."""
    units = {k: v.get("units") for k, v in data["parameters"].items()}
    bad = {k: (units.get(k), u) for k, u in EXPECTED_UNITS.items() if units.get(k) != u}
    if bad:
        raise ValueError(f"POWER units changed (got, expected): {bad}")
    hdr = data["header"]
    if hdr.get("fill_value") != -999.0 or hdr.get("time_standard") != "UTC":
        raise ValueError(f"unexpected POWER header: {hdr}")


def fetch(plat: float, plon: float, start: str, end: str) -> tuple[dict, bytes]:
    params = {"parameters": PARAMETERS, "community": "AG", "latitude": plat, "longitude": plon,
              "start": start, "end": end, "format": "JSON", "time-standard": "UTC"}
    for attempt in range(3):
        r = requests.get(URL, params=params, timeout=120)
        if r.status_code == 200:
            return params, r.content
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(10 * (attempt + 1))
            continue
        break
    raise RuntimeError(f"POWER HTTP {r.status_code} for {plat},{plon}: {r.text[:200]}")


def shard_of(items: list, shard: int, n_shards: int) -> list:
    if n_shards < 1 or not 0 <= shard < n_shards:
        raise ValueError(f"bad shard {shard} of {n_shards}")
    return items[shard::n_shards]


def handler(event, context=None):
    event = event or {}
    start, end = event.get("start", "19910101"), event.get("end", "20251231")
    cmap = cell_map(load_cells(event.get("zones")))
    wanted = shard_of(sorted({(m["power_cell_lat"], m["power_cell_lon"], m["power_key"]) for m in cmap}),
                      int(event.get("shard", 0)), int(event.get("n_shards", 1)))
    existing = {k.rsplit("/", 1)[-1] for k in s3io.list_keys("raw/power/ingest_date=")}
    prefix = f"raw/power/ingest_date={s3io.today()}"
    fetched, cached = [], []
    for plat, plon, key in wanted:
        if f"{key}.json" in existing and not event.get("force"):
            cached.append(key)
            continue
        params, body = fetch(plat, plon, start, end)
        check_response(json.loads(body))
        s3io.put_bytes(f"{prefix}/{key}.json", body, "application/json")
        s3io.put_json(f"{prefix}/{key}.request.json", {"url": URL, "params": params})
        fetched.append(key)
        time.sleep(PAUSE_S)

    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(cmap[0]))
    w.writeheader()
    w.writerows(cmap)
    s3io.put_bytes("raw/power/cell_map.csv", buf.getvalue().encode(), "text/csv")
    s3io.put_bytes("raw/cells/cells.csv", CELLS_CSV.read_bytes(), "text/csv")
    return {"power_cells": len(wanted), "shard": event.get("shard", 0), "fetched": fetched, "cached": cached,
            "cells": len(cmap)}
