# Imagen única de las Lambdas de ingesta (arm64, Python 3.12). Contexto de build = raíz del repo.
#   docker buildx build --platform linux/arm64 --provenance=false -f ingest/Dockerfile -t fieldshift-ingest .
# Cada Lambda elige su handler con image_config.command (ej. ingest.handlers.power.handler).
FROM public.ecr.aws/lambda/python:3.12

# rasterio (GDAL del wheel) necesita libexpat, que la base mínima de Lambda no trae.
RUN dnf install -y expat && dnf clean all

COPY ingest/requirements.txt ${LAMBDA_TASK_ROOT}/requirements.txt
RUN pip install --no-cache-dir --only-binary=:all: -r ${LAMBDA_TASK_ROOT}/requirements.txt

COPY ingest/ ${LAMBDA_TASK_ROOT}/ingest/
COPY data/cells.csv ${LAMBDA_TASK_ROOT}/data/cells.csv
COPY config/zones.yaml config/thresholds.yaml ${LAMBDA_TASK_ROOT}/config/

CMD ["ingest.handlers.power.handler"]
