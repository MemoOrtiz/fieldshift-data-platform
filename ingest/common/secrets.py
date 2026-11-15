"""Earthdata Login credentials from Secrets Manager (never logged)."""
from __future__ import annotations

import json
import os

import boto3


def earthdata() -> tuple[str, str]:
    secret_id = os.environ.get("EARTHDATA_SECRET_ID", "fieldshift/earthdata")
    raw = boto3.client("secretsmanager").get_secret_value(SecretId=secret_id)["SecretString"]
    data = json.loads(raw)
    return data["username"], data["password"]
