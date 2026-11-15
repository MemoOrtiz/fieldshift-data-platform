"""Glue Python shell job (3.9): raw -> silver. Tables: zones, cells, power_daily, soil, terrain.

Arguments: --LAKE_BUCKET  --CODE_ZIP (key of the code bundle)  --SOURCE all|cells|power|soil|terrain
           --DATA_VERSION auto|YYYYMMDDHH
The pure logic lives in glue/lib/silver.py (shipped in the code bundle with config/*.json).
Nothing is written unless every data-quality check passes.
"""
import io
import json
import sys
import zipfile
from datetime import datetime, timezone

import boto3
import pandas as pd
import pyarrow.parquet as pq
from awsglue.utils import getResolvedOptions

ARGS = getResolvedOptions(sys.argv, ["LAKE_BUCKET", "CODE_ZIP", "SOURCE", "DATA_VERSION"])
BUCKET = ARGS["LAKE_BUCKET"]
DATABASE = "fieldshift_silver"
s3 = boto3.client("s3")

# --- code bundle: glue/lib + config/*.json ---
CODE_DIR = "/tmp/fieldshift_code"
with zipfile.ZipFile(io.BytesIO(s3.get_object(Bucket=BUCKET, Key=ARGS["CODE_ZIP"])["Body"].read())) as zf:
    zf.extractall(CODE_DIR)
sys.path.insert(0, CODE_DIR)

import awswrangler as wr  # noqa: E402
from glue.lib import silver  # noqa: E402

with open(CODE_DIR + "/config/thresholds.json") as f:
    THRESHOLDS = json.load(f)
with open(CODE_DIR + "/config/zones.json") as f:
    ZONES = json.load(f)["zones"]


def get(key):
    return s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()


def keys(prefix):
    out = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=prefix):
        out += [o["Key"] for o in page.get("Contents", [])]
    return sorted(out)


def latest_by_name(prefix, suffix):
    """{file stem: key}, keeping the most recent ingest_date for each file name."""
    found = {}
    for k in keys(prefix):  # sorted -> later ingest_date wins
        name = k.rsplit("/", 1)[-1]
        if name.endswith(suffix) and not name.endswith(".request.json"):
            found[name[: -len(suffix)]] = k
    return found


def read_parquet_plain(key):
    """Reads Parquet ignoring pandas metadata written by newer pandas/pyarrow versions."""
    return pq.read_table(io.BytesIO(get(key))).replace_schema_metadata(None).to_pandas()


def write(df, table, version, dtype=None):
    df = df.copy()
    df["data_version"] = version
    wr.s3.to_parquet(
        df=df, path=f"s3://{BUCKET}/silver/{table}/", dataset=True, database=DATABASE,
        table=table, partition_cols=["data_version"], mode="overwrite_partitions", dtype=dtype,
    )
    print(f"written silver.{table}: {len(df)} rows, data_version={version}")


def main():
    source = ARGS["SOURCE"]
    version = ARGS["DATA_VERSION"]
    if version == "auto":
        version = datetime.now(timezone.utc).strftime("%Y%m%d%H")
    # silver power_daily keeps the whole raw_period (1991-2025); gold restricts the indicators to
    # analysis_window and publishes the full daily series (D-2026-11-15).
    period = THRESHOLDS["raw_period"]
    y0, y1 = int(period["start"][:4]), int(period["end"][:4])

    cells_csv = pd.read_csv(io.BytesIO(get("raw/cells/cells.csv")))
    cell_map = pd.read_csv(io.BytesIO(get("raw/power/cell_map.csv")))
    power_keys = latest_by_name("raw/power/ingest_date=", ".json")
    missing = sorted(set(cell_map["power_key"]) - set(power_keys))
    if missing:
        raise RuntimeError(f"POWER cells missing in raw: {missing}")

    responses = {k: json.loads(get(power_keys[k])) for k in sorted(set(cell_map["power_key"]))}
    power_elev = {k: silver.power_elevation(d) for k, d in responses.items()}
    # Cell elevation: mean of a public DEM per cell (ingest_elevation). Without it, cell_elev_m stays NaN
    # and the adjusted temperatures equal the raw ones.
    cell_elev, elev_source = {}, None
    elev_keys = [k for k in keys("raw/elevation/ingest_date=") if k.endswith("/cell_elevation.parquet")]
    if elev_keys:
        elev = read_parquet_plain(elev_keys[-1])
        cell_elev = dict(zip(elev["cell_id"], elev["elev_mean_m"]))
        elev_source = str(elev["source_id"].iloc[0])
    cells = silver.build_cells(cells_csv, cell_map, power_elev, cell_elev, elev_source)
    zones = silver.build_zones(ZONES, cells)
    n_cells = len(cells)
    outputs, errors = {}, []

    errors += silver.check_unique(cells, ["cell_id"], "cells")
    if source in ("all", "cells"):
        outputs["zones"] = (zones, None)
        outputs["cells"] = (cells, {"cell_elev_source": "string"})

    if source in ("all", "power"):
        series = {k: silver.power_json_to_daily(d) for k, d in responses.items()}
        power = silver.build_power_daily(series, cells, y0, y1, float(THRESHOLDS["lapse_rate_c_per_km"]))
        errors += silver.validate_power_daily(power, n_cells, y0, y1)
        power["date"] = power["date"].dt.date
        outputs["power_daily"] = (power, {"date": "date"})

    if source in ("all", "soil"):
        zonal_keys = latest_by_name("raw/soil_zonal/ingest_date=", ".parquet")
        zonal = pd.concat([read_parquet_plain(k) for k in zonal_keys.values()], ignore_index=True)
        soil = silver.build_soil(zonal)
        errors += silver.validate_soil(soil, n_cells)
        outputs["soil"] = (soil, None)

    if source in ("all", "terrain"):
        terrain_keys = [k for k in keys("raw/elevation/ingest_date=") if k.endswith("/cell_terrain.parquet")]
        if not terrain_keys:
            raise RuntimeError("raw terrain missing: invoke ingest_elevation with {\"terrain\": true}")
        terrain = silver.build_terrain(read_parquet_plain(terrain_keys[-1]), cells)
        errors += silver.validate_terrain(terrain, n_cells)
        outputs["terrain"] = (terrain, {"aspect_dominant": "string"})

    if errors:
        raise RuntimeError("data quality failed, nothing written:\n" + "\n".join(errors))
    for table, (df, dtype) in outputs.items():
        write(df, table, version, dtype)
    print(f"silver_build OK: source={source} data_version={version} tables={sorted(outputs)}")


main()
