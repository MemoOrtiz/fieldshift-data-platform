"""Exporta una muestra real de las vistas v_* (2 celdas) a docs/data_sample/*.json para pruebas sin AWS.

Uso: .venv/bin/python scripts/export_sample.py
Mismas columnas y tipos que Athena; NaN -> null. v_cell_daily se limita a 2025 para que pese poco.
"""
import json
import math
import time
from pathlib import Path

import boto3

OUT = Path(__file__).resolve().parents[1] / "docs" / "data_sample"
CELLS = {"saltillo": (25.42, -101.00), "la_laguna": (25.60, -103.20)}  # buscar la celda más cercana
athena = boto3.client("athena", region_name="us-west-2")
ssm = boto3.client("ssm", region_name="us-west-2")
INT = {"bigint", "integer", "smallint", "tinyint"}
FLOAT = {"double", "float", "real", "decimal"}


def cast(value, kind):
    if value is None:
        return None
    if kind in INT:
        return int(value)
    if kind in FLOAT:
        number = float(value)
        return None if math.isnan(number) else round(number, 6)
    if kind == "boolean":
        return value == "true"
    return value


def query(sql: str) -> list[dict]:
    qid = athena.start_query_execution(
        QueryString=sql, WorkGroup="fieldshift", QueryExecutionContext={"Database": "fieldshift_gold"}
    )["QueryExecutionId"]
    while True:
        status = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        if status["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(0.7)
    if status["State"] != "SUCCEEDED":
        raise RuntimeError(status.get("StateChangeReason"))
    rows, meta = [], None
    for page in athena.get_paginator("get_query_results").paginate(QueryExecutionId=qid):
        meta = meta or page["ResultSet"]["ResultSetMetadata"]["ColumnInfo"]
        rows += page["ResultSet"]["Rows"]
    out = []
    for row in rows[1:]:  # first row = header
        values = [c.get("VarCharValue") for c in row["Data"]]
        out.append({m["Name"]: cast(v, m["Type"]) for m, v in zip(meta, values, strict=True)})
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    chosen = {}
    for label, (lat, lon) in CELLS.items():
        sql = f"""SELECT c.cell_id FROM v_cells c JOIN v_cell_soil s ON s.cell_id = c.cell_id
                  WHERE NOT s.low_coverage GROUP BY c.cell_id, c.lat, c.lon
                  ORDER BY pow(c.lat - {lat}, 2) + pow(c.lon - ({lon}), 2) LIMIT 1"""
        chosen[label] = query(sql)[0]["cell_id"]
    ids = ", ".join(f"'{c}'" for c in chosen.values())
    views = {
        "v_cells": f"SELECT * FROM v_cells WHERE cell_id IN ({ids}) ORDER BY cell_id",
        "v_cell_profile": f"SELECT * FROM v_cell_profile WHERE cell_id IN ({ids}) ORDER BY cell_id, decade",
        "v_cell_indicators": f"SELECT * FROM v_cell_indicators WHERE cell_id IN ({ids}) ORDER BY cell_id, year, decade",
        "v_cell_year": f"SELECT * FROM v_cell_year WHERE cell_id IN ({ids}) ORDER BY cell_id, year",
        "v_cell_soil": f"SELECT * FROM v_cell_soil WHERE cell_id IN ({ids}) ORDER BY cell_id, depth_top_cm",
        "v_cell_daily": f"SELECT * FROM v_cell_daily WHERE cell_id IN ({ids}) AND year(date) = 2025 ORDER BY cell_id, date",
        "v_cell_terrain": f"SELECT * FROM v_cell_terrain WHERE cell_id IN ({ids}) ORDER BY cell_id",
        "v_cell_month": f"SELECT * FROM v_cell_month WHERE cell_id IN ({ids}) ORDER BY cell_id, month",
        "v_cell_climate_summary": f"SELECT * FROM v_cell_climate_summary WHERE cell_id IN ({ids}) ORDER BY cell_id",
        "v_sources": "SELECT * FROM v_sources ORDER BY source_id",
    }
    version = ssm.get_parameter(Name="/fieldshift/data_version")["Parameter"]["Value"]
    counts = {}
    for name, sql in views.items():
        rows = query(sql)
        (OUT / f"{name}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")
        counts[name] = len(rows)
    note = "Muestra real de fieldshift_gold. v_cell_daily solo trae 2025 (la vista cubre 1991-2025); el resto, completo para estas celdas."
    meta = {"data_version": version, "cells": chosen, "rows": counts, "note": note}
    (OUT / "README.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n")
    print(meta)


if __name__ == "__main__":
    main()
