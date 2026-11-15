"""Envío único de tareas AppEEARS desde la laptop (excepción aprobada en docs/plan_datos.md §4).

Tareas:
  - smap_points : SPL4SMGP.008 (rootzone, surface, rootzone_pctl), 136 puntos, 2016-01-01..2025-12-31
  - srtm_points : SRTMGL1_NC.003 SRTMGL1_DEM, 136 puntos (producto estático: 2000-02-11..2000-02-21)
  - ndvi_<zona> : MOD13Q1.061 NDVI + pixel_reliability + composite DOY, área = celdas de la zona, NetCDF4

Uso:
  PYTHONPATH=. .venv/bin/python scripts/appeears_submit_once.py --dry-run   # arma JSON, no envía
  PYTHONPATH=. .venv/bin/python scripts/appeears_submit_once.py             # envía las que falten
  PYTHONPATH=. .venv/bin/python scripts/appeears_submit_once.py --status    # solo consulta estado

Credenciales: EARTHDATA_USERNAME / EARTHDATA_PASSWORD desde .env (nunca se imprimen).
Idempotente: si una tarea ya está en data/appeears_tasks.json, no se vuelve a enviar.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import requests

API = "https://appeears.earthdatacloud.nasa.gov/api"
ROOT = Path(__file__).resolve().parents[1]
POINTS = ROOT / "data" / "points.csv"
CELLS_GEOJSON = ROOT / "data" / "cells.geojson"
TASKS_FILE = ROOT / "data" / "appeears_tasks.json"
TIMEOUT = 60

SMAP_LAYERS = [
    "Geophysical_Data_sm_rootzone",
    "Geophysical_Data_sm_surface",
    "Geophysical_Data_sm_rootzone_pctl",
]
NDVI_LAYERS = [
    "_250m_16_days_NDVI",
    "_250m_16_days_pixel_reliability",
    "_250m_16_days_composite_day_of_the_year",
]
WINDOW = ("01-01-2016", "12-31-2025")  # MM-DD-YYYY (formato AppEEARS)
SRTM_WINDOW = ("02-11-2000", "02-21-2000")


def load_env(path: Path) -> None:
    """Carga KEY=VALUE de .env en os.environ sin imprimir nada."""
    if not path.exists():
        sys.exit(f"No existe {path}")
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


def login() -> str:
    user = os.environ.get("EARTHDATA_USERNAME")
    pwd = os.environ.get("EARTHDATA_PASSWORD")
    if not user or not pwd:
        sys.exit("Faltan EARTHDATA_USERNAME / EARTHDATA_PASSWORD en .env")
    r = requests.post(f"{API}/login", auth=(user, pwd), timeout=TIMEOUT)
    if r.status_code != 200:
        sys.exit(f"Login AppEEARS falló: HTTP {r.status_code} {r.text[:200]}")
    return r.json()["token"]


def read_points() -> list[dict]:
    with POINTS.open() as f:
        rows = list(csv.DictReader(f))
    return [
        {"id": r["ID"], "latitude": float(r["Latitude"]), "longitude": float(r["Longitude"])}
        for r in rows
    ]


def layers(product: str, names: list[str]) -> list[dict]:
    return [{"product": product, "layer": n} for n in names]


def zone_envelope(zone_id: str, feats: list[dict]) -> dict:
    """Rectángulo (lon/lat) que envuelve los polígonos de las celdas de una zona."""
    xs, ys = [], []
    for f in feats:
        for ring in f["geometry"]["coordinates"]:
            for x, y in ring:
                xs.append(x)
                ys.append(y)
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return {
        "type": "Feature",
        "properties": {"zone_id": zone_id, "n_cells": len(feats)},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]],
        },
    }


def build_tasks() -> dict[str, dict]:
    pts = read_points()
    tasks: dict[str, dict] = {
        "fieldshift_smap_points": {
            "task_type": "point",
            "task_name": "fieldshift_smap_points",
            "params": {
                "dates": [{"startDate": WINDOW[0], "endDate": WINDOW[1]}],
                "layers": layers("SPL4SMGP.008", SMAP_LAYERS),
                "coordinates": pts,
            },
        },
        "fieldshift_srtm_points": {
            "task_type": "point",
            "task_name": "fieldshift_srtm_points",
            "params": {
                "dates": [{"startDate": SRTM_WINDOW[0], "endDate": SRTM_WINDOW[1]}],
                "layers": layers("SRTMGL1_NC.003", ["SRTMGL1_DEM"]),
                "coordinates": pts,
            },
        },
    }
    gj = json.loads(CELLS_GEOJSON.read_text())
    by_zone: dict[str, list] = {}
    for feat in gj["features"]:
        by_zone.setdefault(feat["properties"]["zone_id"], []).append(feat)
    for zone_id, feats in sorted(by_zone.items()):
        name = f"fieldshift_ndvi_{zone_id}"
        tasks[name] = {
            "task_type": "area",
            "task_name": name,
            "params": {
                "dates": [{"startDate": WINDOW[0], "endDate": WINDOW[1]}],
                "layers": layers("MOD13Q1.061", NDVI_LAYERS),
                # Un solo polígono por zona (envolvente de sus celdas): AppEEARS genera
                # archivos por polígono y con 20-45 celdas excede su máximo (HTTP 400).
                "geo": {"type": "FeatureCollection", "features": [zone_envelope(zone_id, feats)]},
                "output": {"format": {"type": "netcdf4"}, "projection": "geographic"},
            },
        }
    return tasks


def load_registry() -> dict:
    return json.loads(TASKS_FILE.read_text()) if TASKS_FILE.exists() else {"tasks": {}}


def save_registry(reg: dict) -> None:
    TASKS_FILE.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n")


def get_task(token: str, task_id: str) -> dict:
    r = requests.get(
        f"{API}/task/{task_id}", headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT
    )
    r.raise_for_status()
    return r.json()


def summarize(name: str, info: dict) -> str:
    est = info.get("estimate") or {}
    return (
        f"{name:32s} {info.get('task_id', '?'):38s} status={info.get('status', '?'):11s} "
        f"estimate={json.dumps(est) if est else '-'}"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="arma las tareas sin enviar")
    ap.add_argument("--status", action="store_true", help="solo consulta el estado")
    args = ap.parse_args()

    tasks = build_tasks()
    if args.dry_run:
        for name, t in tasks.items():
            p = t["params"]
            n = len(p.get("coordinates", [])) or len(p["geo"]["features"])
            print(f"{name:32s} {t['task_type']:5s} n={n:3d} dates={p['dates'][0]} "
                  f"layers={[x['layer'] for x in p['layers']]}")
        return

    load_env(ROOT / ".env")
    token = login()
    reg = load_registry()
    headers = {"Authorization": f"Bearer {token}"}

    if not args.status:
        for name, body in tasks.items():
            if name in reg["tasks"]:
                print(f"{name}: ya enviada ({reg['tasks'][name]['task_id']}), se omite")
                continue
            r = requests.post(f"{API}/task", json=body, headers=headers, timeout=TIMEOUT)
            if r.status_code not in (200, 202):
                print(f"{name}: ERROR HTTP {r.status_code} {r.text[:300]}")
                continue
            task_id = r.json()["task_id"]
            reg["tasks"][name] = {
                "task_id": task_id,
                "task_type": body["task_type"],
                "submitted_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            }
            save_registry(reg)  # guardar después de cada envío
            print(f"{name}: enviada -> {task_id}")

    for name, meta in reg["tasks"].items():
        info = get_task(token, meta["task_id"])
        meta["status"] = info.get("status")
        meta["estimate"] = info.get("estimate")
        meta["checked_utc"] = datetime.now(UTC).isoformat(timespec="seconds")
        print(summarize(name, {**meta, **info}))
    save_registry(reg)


if __name__ == "__main__":
    main()
