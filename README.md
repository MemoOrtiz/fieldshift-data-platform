# Field Shift — Data Platform

Agro-climatic data platform built for the **NASA Space Apps Challenge 2026**, "Field Shift: Adapting Farms with
NASA Data". It turns open Earth-science data into indicators that a decision-support app uses to compare crop
rotations for farmers in **Coahuila, Mexico**.

This repository holds the **data engineering** part only: ingestion, transformation, data quality, publication
and the SQL contract. The API, recommendation engine and web app were built separately.

## What it produces

- **2,992 analysis cells** of about 9 km (EASE-Grid 2.0) covering the bounding box of Coahuila, grouped into
  5 approximate regions. The box also includes parts of neighboring states and of Texas.
- Daily weather for **1991-2025**; indicators and climatology for **2016-2025**.
- Frost, heat, heavy rain, dry spells, reference evapotranspiration, soil-moisture percentiles, wind, soil
  properties and terrain.
- SQL views on Amazon Athena, with a documented contract. Documented version: `data_version = 2026111508`.

## Architecture

```
NASA POWER ──────► Lambda ──┐
SoilGrids WCS ───► Lambda ──┼─► S3 raw/ ─► Glue (silver) ─► silver/ ─► Glue (gold) ─► gold/
Copernicus DEM ──► Lambda ──┘                                                │
                                     Glue Data Catalog + Athena views + SSM data version
                                                                             │
                                                                      read-only consumers
```

- **Ingestion:** one container image, one AWS Lambda handler per source. Writes only to `raw/`.
- **Transformation:** two AWS Glue Python shell jobs (Python 3.9, pandas). No Spark.
- **Publication:** each run writes a new `data_version` partition, recreates the views and updates an SSM
  parameter. Jobs write nothing if a data-quality check fails.
- **Storage trick:** weather is stored once per NASA POWER square (84 squares). The daily view fans it out to
  cells and computes elevation-adjusted temperatures and ET0 in SQL.
- **Infrastructure:** Terraform (`infra/data/`), region `us-west-2`.

## Data sources and attribution

| Source | Used for | Resolution | Terms |
|---|---|---|---|
| [NASA POWER](https://power.larc.nasa.gov/) (NASA LaRC), MERRA-2 based | Temperature, rain, wind, radiation, humidity, root-zone wetness | ~55 km, daily | NASA open data; cite NASA POWER |
| [SoilGrids 2.0](https://soilgrids.org/) (ISRIC) | Texture, pH, organic carbon, nitrogen, CEC, bulk density, water retention | 250 m | CC BY 4.0 |
| [Copernicus DEM GLO-90](https://registry.opendata.aws/copernicus-dem/) (ESA / Copernicus, **not NASA**) | Elevation and terrain | ~90 m | Copernicus DEM license, attribution required |

**Not integrated:** SMAP L4 soil moisture and MODIS NDVI were requested through NASA AppEEARS, but the data did
not arrive in time. Soil moisture therefore comes from POWER `GWETROOT` (model output), and the NDVI-based
columns are empty. Both sources are listed as `not_used` in `v_sources`.

## Views

| View | Grain | Notes |
|---|---|---|
| `v_cells` | cell | Geometry, elevation, region |
| `v_cell_profile` | cell × 10-day period | Climatology and vulnerable periods |
| `v_cell_indicators` | cell × year × period | Indicators for historical-year scoring |
| `v_cell_year` | cell × year | Annual series |
| `v_cell_soil` | cell × depth | Soil properties, available water, erodibility |
| `v_cell_daily` | cell × day | 1991-2025 daily series |
| `v_cell_terrain` | cell | Slope, aspect, cold-air pooling estimate |
| `v_sources` | source | Attribution |
| `v_cell_month` | cell × month | Published, **not used by the app** |
| `v_cell_climate_summary` | cell | Long-term summary. Published, **not used by the app** |

The first eight views also return `data_version`, so a consumer can reject rows from a different publication.
Always filter by `cell_id`. Columns and units are documented in [`docs/data_contract.md`](docs/data_contract.md)
(in Spanish).

## Repository layout

```
config/       zones and design thresholds
data/         cell list and GeoJSON
ingest/       Lambda handlers and shared grid / terrain code
glue/         pure transformation libraries (lib/) and Glue jobs (jobs/)
athena/       view templates and example / validation queries
infra/data/   Terraform stack
scripts/      packaging, grid build, query and sample export helpers
tests/        unit tests
docs/         contract, data quality report, access guide and background documents
```

Code and identifiers are in English; most documentation is in Spanish. Some documents under `docs/` describe
earlier plans and are kept as background. For the published data, the contract and the quality report take
precedence.

## Running the tests

With Python 3.12 in a virtual environment. On minimal Linux images, `rasterio` also needs the system library
`libexpat` (`apt-get install libexpat1` on Debian-based images):

```bash
pip install numpy pandas pyarrow pyproj pyyaml requests boto3 rasterio duckdb pytest ruff
PYTHONPATH=. python -m pytest tests -q
ruff check .
```

Glue code must also run with the Glue versions:

```bash
docker run --rm -v "$PWD":/w -w /w python:3.9-slim sh -c \
  "pip install -q pandas==1.4.2 numpy==1.22.3 pytest pyyaml; PYTHONPATH=. python -m pytest tests/glue -q -p no:cacheprovider"
```

## Deploying

Deploying creates billable AWS resources. Review every plan before applying it.

```bash
cp infra/data/terraform.tfvars.example infra/data/terraform.tfvars   # set your account ID
cp infra/data/backend.example.hcl infra/data/backend.hcl             # set your state bucket
python scripts/package_glue.py
terraform -chdir=infra/data init -backend-config=backend.hcl
terraform -chdir=infra/data plan
```

The state bucket must exist beforehand. `terraform validate` passes on a clean clone. The Lambda functions need the ingestion image
(`ingest/Dockerfile`, arm64) in the ECR repository before they can be created, so a first deployment has to
create the repository first. Earthdata credentials, only needed for AppEEARS, go into AWS Secrets Manager and
never into the repository. A deployment from an empty account has not been tested.

Note: the gold job recreates the views and publishes the data version in the same run.

## Limitations

- Values describe a **9 km zone, not a field**. Weather comes from ~55 km squares shared by many cells; only
  temperature varies between cells of a square, through a fixed 6.5 °C/km elevation correction (an estimate).
- Soil moisture is model output; there is no observed vegetation index.
- Soil values are global model estimates. No phosphorus, potassium or micronutrients; some cells have
  implausibly low available water in the source data.
- Probabilities use a 10-year window, so they move in steps of 0.1.
- No hail or irrigation-water quality data.
- Thresholds are design parameters, not scientific facts, and have not been reviewed by an agronomist.

**This is decision support. It does not replace the farmer's judgment or local agronomic advice.**

## Status

Hackathon project, not actively developed. The companion application has been taken offline.
