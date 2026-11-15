"""Corre una consulta en el workgroup fieldshift e imprime el resultado (para verificar silver/gold).

Uso: .venv/bin/python scripts/athena_query.py "SELECT ..." [database]
"""
import sys
import time

import boto3

athena = boto3.client("athena", region_name="us-west-2")


def run(sql: str, database: str = "fieldshift_silver") -> list[list[str]]:
    qid = athena.start_query_execution(
        QueryString=sql, WorkGroup="fieldshift", QueryExecutionContext={"Database": database}
    )["QueryExecutionId"]
    while True:
        q = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        if q["Status"]["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if q["Status"]["State"] != "SUCCEEDED":
        raise RuntimeError(q["Status"].get("StateChangeReason", q["Status"]["State"]))
    rows = athena.get_query_results(QueryExecutionId=qid, MaxResults=200)["ResultSet"]["Rows"]
    scanned = q["Statistics"]["DataScannedInBytes"]
    out = [[c.get("VarCharValue", "NULL") for c in r["Data"]] for r in rows]
    print(f"-- {scanned / 1e6:.2f} MB escaneados")
    return out


if __name__ == "__main__":
    for row in run(sys.argv[1], *(sys.argv[2:3])):
        print(" | ".join(row))
