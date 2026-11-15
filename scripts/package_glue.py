"""Builds build/fieldshift_glue.zip: glue/lib + config as JSON + athena/views (Glue jobs read it from s3://<lake>/code/).

Uso: .venv/bin/python scripts/package_glue.py   (Terraform sube el zip y los scripts de glue/jobs/)
"""
import json
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "fieldshift_glue.zip"
FIXED_DATE = (2026, 1, 1, 0, 0, 0)  # zip reproducible: mismo contenido -> mismo hash


def add(zf: zipfile.ZipFile, name: str, data: bytes) -> None:
    zf.writestr(zipfile.ZipInfo(name, FIXED_DATE), data)


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        add(zf, "glue/__init__.py", b"")
        for path in sorted((ROOT / "glue" / "lib").glob("*.py")):
            add(zf, f"glue/lib/{path.name}", path.read_bytes())
        for name in ("thresholds", "zones"):
            cfg = yaml.safe_load((ROOT / "config" / f"{name}.yaml").read_text())
            add(zf, f"config/{name}.json", json.dumps(cfg, ensure_ascii=False, indent=1).encode())
        for path in sorted((ROOT / "athena" / "views").glob("*.sql")):
            add(zf, f"athena/views/{path.name}", path.read_bytes())
    print(OUT, OUT.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
