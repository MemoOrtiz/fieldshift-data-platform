"""Small S3 helpers shared by the ingest Lambdas (raw/ layer only)."""
from __future__ import annotations

import json
import os
from datetime import UTC, datetime

import boto3

_s3 = None


def bucket() -> str:
    return os.environ["LAKE_BUCKET"]


def client():
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3")
    return _s3


def today() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def put_bytes(key: str, body: bytes, content_type: str = "application/octet-stream") -> None:
    client().put_object(Bucket=bucket(), Key=key, Body=body, ContentType=content_type)


def put_json(key: str, obj) -> None:
    put_bytes(key, json.dumps(obj, ensure_ascii=False).encode(), "application/json")


def list_keys(prefix: str) -> list[str]:
    keys: list[str] = []
    for page in client().get_paginator("list_objects_v2").paginate(Bucket=bucket(), Prefix=prefix):
        keys += [o["Key"] for o in page.get("Contents", [])]
    return keys


def get_bytes(key: str) -> bytes:
    return client().get_object(Bucket=bucket(), Key=key)["Body"].read()


def object_sizes(prefix: str) -> dict[str, int]:
    sizes: dict[str, int] = {}
    for page in client().get_paginator("list_objects_v2").paginate(Bucket=bucket(), Prefix=prefix):
        sizes.update({o["Key"]: o["Size"] for o in page.get("Contents", [])})
    return sizes


def upload_stream(key: str, fileobj) -> None:
    """Streams a file-like object to S3 (multipart when large), without loading it in memory."""
    client().upload_fileobj(fileobj, bucket(), key)
