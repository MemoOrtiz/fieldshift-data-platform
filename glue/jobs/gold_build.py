"""Glue Python shell job (3.9): silver -> gold, Athena views and published data_version.

Arguments: --LAKE_BUCKET  --CODE_ZIP  --DATA_VERSION auto|YYYYMMDDHH  --SSM_PARAMETER  --WORKGROUP
Tables (fieldshift_gold): indicators_decade, climatology_decade, indicators_year, soil_profile, cells,
zones, sources, power_square_daily, terrain, climate_month, climate_summary (gold v2.1).
Then the views v_* are recreated on the new data_version and SSM is updated.
Stage 2 (decision C4): the daily weather is stored once per POWER square; v_cell_daily joins it with cells
and computes the elevation-adjusted temperatures and ET0 in SQL. The indicators are computed per cell in
batches of BATCH_SIZE cells (job timeout 60 min; ~5 ms per cell-decade series).
The former table `daily` (per cell) keeps only its old partitions (history); nothing new is written there.
Nothing is written or published unless every data-quality check passes.
"""
import glob
import io
import json
import sys
import time
import zipfile
from datetime import datetime, timezone

import boto3
from awsglue.utils import getResolvedOptions

ARGS = getResolvedOptions(sys.argv, ["LAKE_BUCKET", "CODE_ZIP", "DATA_VERSION", "SSM_PARAMETER", "WORKGROUP"])
BUCKET = ARGS["LAKE_BUCKET"]
SILVER_DB, GOLD_DB = "fieldshift_silver", "fieldshift_gold"
s3 = boto3.client("s3")

CODE_DIR = "/tmp/fieldshift_code"
with zipfile.ZipFile(io.BytesIO(s3.get_object(Bucket=BUCKET, Key=ARGS["CODE_ZIP"])["Body"].read())) as zf:
    zf.extractall(CODE_DIR)
sys.path.insert(0, CODE_DIR)

import awswrangler as wr  # noqa: E402
from glue.lib import gold  # noqa: E402

with open(CODE_DIR + "/config/thresholds.json") as f:
    THRESHOLDS = json.load(f)
BATCH_SIZE = 200
T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:7.1f} s] {msg}", flush=True)


def latest_silver(table):
    """(DataFrame, data_version) of the most recent silver partition of a table."""
    prefix = f"silver/{table}/"
    resp = s3.list_objects_v2(Bucket=BUCKET, Prefix=prefix, Delimiter="/")
    versions = sorted(p["Prefix"].rstrip("/").split("=")[-1] for p in resp.get("CommonPrefixes", []))
    if not versions:
        raise RuntimeError(f"silver table without data: {table}")
    df = wr.s3.read_parquet(path=f"s3://{BUCKET}/{prefix}data_version={versions[-1]}/")
    return df, versions[-1]


def write(df, table, version, dtype=None):
    df = df.copy()
    df["data_version"] = version
    wr.s3.to_parquet(
        df=df, path=f"s3://{BUCKET}/gold/{table}/", dataset=True, database=GOLD_DB, table=table,
        partition_cols=["data_version"], mode="overwrite_partitions", dtype=dtype, schema_evolution=True,
    )
    log(f"written gold.{table}: {len(df)} rows, data_version={version}")


def main():
    version = ARGS["DATA_VERSION"]
    if version == "auto":
        version = datetime.now(timezone.utc).strftime("%Y%m%d%H")

    square, v_power = latest_silver("power_square_daily")
    cells, v_cells = latest_silver("cells")
    zones, _ = latest_silver("zones")
    soil, v_soil = latest_silver("soil")
    terrain, v_terrain = latest_silver("terrain")
    log(f"silver versions: power_square_daily={v_power} cells={v_cells} soil={v_soil} terrain={v_terrain}; "
        f"{len(cells)} cells, {square['power_key'].nunique()} POWER squares, {len(square)} square-days")

    decades, clim, years = gold.build_indicators_batched(square, cells, THRESHOLDS, BATCH_SIZE, log)
    month, summary = gold.build_climate_batched(square, cells, THRESHOLDS, BATCH_SIZE, log)
    sources = gold.build_sources(datetime.now(timezone.utc).strftime("%Y-%m-%d"), THRESHOLDS,
                                 has_elevation=bool(cells["cell_elev_m"].notna().all()))

    errors = gold.validate_gold(decades, clim, years, len(cells), THRESHOLDS)
    errors += gold.validate_square_daily(square, cells, THRESHOLDS)
    errors += gold.validate_climate(month, summary, len(cells), THRESHOLDS)
    if len(soil) != len(cells) * 3:
        errors.append(f"soil_profile: {len(soil)} rows, expected {len(cells) * 3}")
    if len(terrain) != len(cells) or set(terrain["cell_id"]) != set(cells["cell_id"]):
        errors.append(f"terrain: {len(terrain)} rows, expected one per cell ({len(cells)})")
    if errors:
        raise RuntimeError("data quality failed, nothing published:\n" + "\n".join(errors))

    write(decades, "indicators_decade", version, {"sm_src": "string"})
    write(clim, "climatology_decade", version, {"vulnerable_reasons": "string", "bare_prob": "double"})
    write(years, "indicators_year", version)
    write(soil, "soil_profile", version)
    write(cells, "cells", version, {"cell_elev_source": "string"})
    write(zones, "zones", version)
    write(sources, "sources", version)
    write(square.sort_values(["power_key", "date"]), "power_square_daily", version, {"date": "date"})
    write(terrain, "terrain", version, {"aspect_dominant": "string"})
    write(month, "climate_month", version)
    write(summary, "climate_summary", version, {"rainy_months": "string"})

    for path in sorted(glob.glob(CODE_DIR + "/athena/views/*.sql")):
        with open(path) as f:
            sql = f.read().replace("{data_version}", version)
        qid = wr.athena.start_query_execution(sql=sql, database=GOLD_DB, workgroup=ARGS["WORKGROUP"])
        wr.athena.wait_query(query_execution_id=qid)
        log("view recreated: " + path.rsplit("/", 1)[-1])

    ssm = boto3.client("ssm")
    ssm.put_parameter(Name=ARGS["SSM_PARAMETER"], Value=version, Type="String", Overwrite=True)
    log(f"gold_build OK: published data_version={version}")


main()
