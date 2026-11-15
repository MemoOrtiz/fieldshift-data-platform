"""appeears_poll: when an AppEEARS task is done, copy its bundle as-is to raw/appeears/.

Runs every 15 min (EventBridge). State lives in raw/appeears/tasks.json (written first by
scripts/appeears_submit_once.py). Resumable: files already in S3 with the same size are skipped,
and it stops before the Lambda timeout; the next run continues.
Output: raw/appeears/{task_name}/{file_name}   (CSV for point tasks, NetCDF4 for area tasks, + metadata)
"""
from __future__ import annotations

import json
import time
from datetime import UTC, datetime

import requests

from ingest.common import s3io
from ingest.common.secrets import earthdata

API = "https://appeears.earthdatacloud.nasa.gov/api"
TASKS_KEY = "raw/appeears/tasks.json"
PAUSE_S = 1.5
SAFETY_MS = 90_000  # stop starting new files when less than this is left


def pending_tasks(registry: dict) -> list[str]:
    """Task names whose bundle is not fully in raw yet (failed/deleted tasks are not retried)."""
    return [n for n, t in registry["tasks"].items()
            if not t.get("downloaded") and t.get("status") not in ("error", "deleted", "expired")]


def files_to_download(bundle_files: list[dict], prefix: str, existing: dict[str, int]) -> list[dict]:
    """Bundle files missing in S3 or with a different size. Keeps the bundle's relative file name."""
    todo = []
    for f in bundle_files:
        key = f"{prefix}/{f['file_name']}"
        if existing.get(key) != f["file_size"]:
            todo.append({**f, "key": key})
    return todo


def login() -> dict:
    user, pwd = earthdata()
    r = requests.post(f"{API}/login", auth=(user, pwd), timeout=60)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['token']}"}


def save(registry: dict) -> None:
    s3io.put_json(TASKS_KEY, registry)


def handler(event=None, context=None):
    registry = json.loads(s3io.get_bytes(TASKS_KEY))
    names = pending_tasks(registry)
    if not names:
        return {"pending": 0, "message": "all bundles already in raw"}

    headers = login()
    report = {}
    for name in names:
        task = registry["tasks"][name]
        time.sleep(PAUSE_S)  # AppEEARS rate-limits bursts (HTTP 429)
        info = requests.get(f"{API}/task/{task['task_id']}", headers=headers, timeout=60)
        if info.status_code == 429 or info.status_code >= 500:
            report[name] = f"skipped (HTTP {info.status_code}), next run retries"
            continue
        info.raise_for_status()
        task["status"] = info.json().get("status")
        task["checked_utc"] = datetime.now(UTC).isoformat(timespec="seconds")
        report[name] = task["status"]
        if task["status"] != "done":
            continue

        b = requests.get(f"{API}/bundle/{task['task_id']}", headers=headers, timeout=60)
        b.raise_for_status()
        files = b.json()["files"]
        prefix = f"raw/appeears/{name}"
        todo = files_to_download(files, prefix, s3io.object_sizes(prefix + "/"))
        out_of_time = False
        for f in todo:
            if context is not None and context.get_remaining_time_in_millis() < SAFETY_MS:
                out_of_time = True
                break
            url = f"{API}/bundle/{task['task_id']}/{f['file_id']}"
            with requests.get(url, headers=headers, stream=True, allow_redirects=True, timeout=300) as r:
                r.raise_for_status()
                r.raw.decode_content = True
                s3io.upload_stream(f["key"], r.raw)
        if out_of_time:
            report[name] = "done (download in progress)"
            break
        sizes = s3io.object_sizes(prefix + "/")
        missing = files_to_download(files, prefix, sizes)
        if missing:
            report[name] = f"done ({len(missing)} files with size mismatch, will retry)"
            continue
        task["downloaded"] = True
        task["downloaded_utc"] = datetime.now(UTC).isoformat(timespec="seconds")
        task["files"] = [{"key": f"{prefix}/{f['file_name']}", "size": f["file_size"]} for f in files]
        report[name] = f"downloaded ({len(files)} files)"
        save(registry)

    save(registry)
    return {"pending": len(pending_tasks(registry)), "tasks": report}
