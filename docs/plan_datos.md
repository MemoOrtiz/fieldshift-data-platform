# Plan de ingeniería de datos — Field Shift / RotaSat (v2, con tus decisiones)

> **Documento histórico** (plan del 14-nov). Varias decisiones cambiaron; el estado actual está en
> `data_contract.md` y `data_infra.md`.

> Al aprobarlo se escribe en `docs/plan_datos.md`. Fecha: sáb 14-nov-2026 ≈ H5 (H0 = 09:00). Congelación: H32.
> Prioridad: **MVP funcional y rápido**. Arquitectura: **Lambda por fuente → S3 raw → Glue (Python shell) → silver/gold → Athena**. Nada se procesa en la laptop.
> Entorno local revisado: aws-cli 2 (perfil `default`), Docker, Python 3.12, Mac arm64. **No hay SAM ni `~/.netrc`.**

## 1. Resumen

1. **BE**: gold de las 4 zonas de Coahuila (~140 celdas) en Athena `fieldshift_gold`, con 6 vistas `v_*` (BE solo hace `WHERE cell_id = ?`) y `docs/data_contract.md`.
2. **TL**: la pila `fieldshift-data` (S3, Glue, Athena, Lambdas de ingesta, SSM), separada de la pila de la app.
3. **SCI**: indicadores en `glue/lib/indicators.py` con pruebas y consultas de validación.
4. **Todos**: `docs/data_quality.md` y la tabla `sources` (atribuciones).
5. Ventana de análisis común **2016-2025** para todas las fuentes.

## 2. Decisiones (revisión crítica ya resuelta)

| # | Decisión |
|---|---|
| R1 | **Las vistas no exponen `data_version`**: filtran la versión vigente por dentro y se recrean al publicar. BE solo hace `WHERE cell_id = ?`. Para que no vea datos viejos por el reuse de Athena: BE usa `MaxAgeInMinutes = 60` (no 10080) y, después de cada publicación (≤ 3 en el hackathon: V0, +SMAP, +NDVI), avisamos para que reinicie su caché. |
| R2 | **Glue Python shell 3.9** (`library-set=analytics`: pandas 1.4.2, awswrangler 2.15.1, boto3 1.21). `glue/` se escribe compatible con 3.9 (ruff `target-version="py39"`: sin `match` ni `X \| None` en tiempo de ejecución). Sin `--additional-python-modules` para no depender de pip en el arranque. Solo **2 jobs**: `silver_build` (parámetro `--source`) y `gold_build` (gold + vistas + SSM). |
| R3 | **Una Lambda por fuente** (imagen de contenedor **arm64**, Python 3.12, mismo Dockerfile y un handler por fuente): `ingest_power`, `ingest_soil`, `appeears_submit`, `appeears_poll`. Sin EventBridge programado: se invocan a mano con `aws lambda invoke`, salvo `appeears_poll`, que va cada 15 min mientras haya tareas pendientes. arm64 porque Docker en Mac arm64 construye nativo y rasterio tiene wheels aarch64 (sin compilar GDAL). Despliegue con `aws cloudformation deploy` + ECR (no hay SAM instalado). |
| R4 | **Todo en UTC en silver**: POWER se pide con `time-standard=UTC`. Matiz: el "día" de Tmin/Tmax va de 18:00 a 18:00 hora local. La Tmin de madrugada (~12-13 UTC) cae completa en su día, así que no afecta las heladas. |
| R5 | **POWER: una llamada por cuadro de 0.5°** (~55 km). Todas las celdas de 9 km dentro del mismo cuadro comparten su serie, así que son ~10-15 llamadas en total, no 140. Las coordenadas del cuadro se guardan tal como las devuelve POWER. |
| R6 | **Altura sin "amarrarla" a POWER**: cada celda de 9 km tiene su propia elevación (`cell_elev_m`, SRTM) y se corrige la temperatura de POWER por altura: `t_adj = t_power − 6.5 °C/km × (cell_elev_m − power_elev_m)`. Así cada celda se comporta como su propia "subzona", sin dibujar subzonas a mano. La tasa de 6.5 °C/km es un parámetro de `thresholds.yaml` (la revisa SCI) y el resultado se etiqueta como **estimación**. Heladas y calor se calculan sobre `t_adj`; también se guarda el valor crudo. Elevación: SRTM `SRTMGL1_NC.003` por puntos en la misma tarea de AppEEARS (valor en el centroide). V1: media de la celda con el DEM COG público de AWS. |
| R7 | **"Vulnerable" con piso absoluto**: una decena es vulnerable si su probabilidad supera el P75 de la celda **y** es ≥ 0.2. Se propone a SCI (ver nota). |
| R8 | **Ventana común 2016-2025** (10 años completos) para POWER, SMAP y NDVI. Peso: irrelevante (todo cabe en MB). Costo estadístico: con 10 años las probabilidades van en pasos de 0.1. Es aceptable para el MVP y se declara en el contrato. POWER se baja 1991-2025 a raw (la misma llamada, sin costo extra) por si luego se amplía; la ventana es un parámetro (`analysis_window`). |
| R9 | Se pide además `sm_rootzone_pctl` de SMAP, solo para validar nuestro percentil. |
| R10 | **SoilGrids en Lambda en abanico**: una invocación por (zona, variable) = 32 invocaciones de ~1-3 min (9 GeoTIFF pequeños + media zonal). Ninguna se acerca a 15 min. Se lanzan con un bucle de `aws lambda invoke --invocation-type Event`. Plan B: COG/VRT de ISRIC con `/vsicurl/` (verificar). |
| R11 | Se agrega `frost_days_m2` (Tmin < −2 °C) para cultivos de invierno. Lo valida SCI. |
| R12 | Workgroup con un límite de 1 GB por consulta; se ajusta cuando conozcamos el peso real. |
| R13 | Se recortan alcances (ver §4): NDVI se lanza ya, pero es V1. Gold V0 sale con POWER + SoilGrids + humedad GWETROOT y se reemplaza con SMAP cuando llegue. |
| R14 | (14-nov) Infraestructura con **Terraform** (`infra/data/`), no CloudFormation; estado en bucket propio. Elevación con **Copernicus DEM GLO-90** (ESA) en lugar de SRTM por AppEEARS, por la cola. |
| R15 | (15-nov) **Gold v1** para cubrir la app (`docs/guia-de-la-app.md`), sin depender de AppEEARS: (1) `v_cell_daily` 1991-2025 + ET0 diaria; (2) terreno por celda (pendiente, orientación, bajíos fríos); (3) agua disponible (`awc_mm_per_m`) y factor K. Fuera por ahora: clima futuro NEX-GDDP, GRACE-FO, calidad del agua, rendimiento. |

**Nota: ¿qué es SCI?** Es uno de los roles del equipo definidos en el plan del equipo: la persona "científica" que cura el catálogo de cultivos, escribe las reglas agronómicas y **define** los indicadores (qué es helada, qué umbral de calor, etc.). Nosotros los implementamos; los umbrales los aprueba SCI. Si nadie tiene ese rol, decides tú y queda marcado como "parámetro de diseño".

**R7 explicado**: hoy la regla dice "una decena es vulnerable si su riesgo está en el 25 % más alto de las 36 decenas de esa celda". Por construcción, eso siempre marca ~9 decenas como vulnerables, aunque la celda casi nunca tenga heladas. El piso (≥ 0.2, es decir, ocurre al menos 2 de cada 10 años) evita marcar riesgos que en realidad son raros.

## 3. Verificación de datos externos (hecha con documentación oficial el 14-nov)

| Dato | Resultado | Fuente |
|---|---|---|
| SMAP `SPL4SMGP.008` | `Geophysical_Data_sm_rootzone`, `Geophysical_Data_sm_surface` (m³/m³), `Geophysical_Data_sm_rootzone_pctl` (%). float32, sin escala, relleno −9999 | [AppEEARS product](https://appeears.earthdatacloud.nasa.gov/api/product/SPL4SMGP.008) |
| MODIS `MOD13Q1.061` | `_250m_16_days_NDVI` (×0.0001, relleno −3000), `_250m_16_days_pixel_reliability` (0-3, relleno −1), `_250m_16_days_composite_day_of_the_year` | [AppEEARS product](https://appeears.earthdatacloud.nasa.gov/api/product/MOD13Q1.061) |
| Límites de AppEEARS | No hay un máximo de puntos documentado. Token ~48 h, enlaces de descarga 48 h, bundle ~30 días. **Se comprueba al enviar** con `estimate.request_size`; si falla, 1 tarea por zona | [AppEEARS API](https://appeears.earthdatacloud.nasa.gov/api/) |
| EASE-Grid 2.0 9 km | 3856 × 1624, EPSG:6933, X0 −17367530.44, Y0 7314540.83, 9008.05 m. Coincide con el plan inicial | [NSIDC](https://nsidc.org/data/user-resources/help-center/guide-ease-grids) |
| SoilGrids | Todos los factores del plan inicial son correctos, incluidos **nitrogen cg/kg ÷100 → g/kg** y **cec mmol(c)/kg ÷10 → cmol(c)/kg** | [ISRIC FAQ](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_01.html) |
| POWER | `WS10M_MAX` existe en DAILY/AG. ≤ 20 parámetros por punto. Día en LST por defecto (pedimos UTC). Bloquea a quien repite la misma ubicación | [POWER daily](https://power.larc.nasa.gov/docs/services/api/temporal/daily/), [WS10M_MAX](https://power.larc.nasa.gov/api/system/manager/parameters/WS10M_MAX?community=AG&temporal=DAILY) |
| Glue Python shell | 3.9 + analytics: pandas 1.4.2, numpy 1.22.3, awswrangler 2.15.1, boto3 1.21.21. pyarrow no aparece listado, pero awswrangler lo requiere | [AWS Glue docs](https://docs.aws.amazon.com/glue/latest/dg/add-job-python.html) |

Se comprueban **solos en la primera ejecución real** (el código falla con un mensaje claro si no coinciden): las unidades de `WS10M_MAX` en el encabezado de POWER, el nombre de las columnas del CSV de AppEEARS, `import pyarrow` en Glue y que el `cell_id` propio coincida con el píxel SMAP que devuelve AppEEARS.

## 4. Pasos (orden de ejecución; un paso por petición)

| # | Tarea | Salida | Prueba | h | Depende | Plan B |
|---|---|---|---|---|---|---|
| 1 | `config/zones.yaml`, `config/thresholds.yaml` (con `analysis_window`, `lapse_rate`), `ingest/common/grid.py` + pruebas | `cells` y `points.csv` (140 filas) | 3 puntos conocidos → celda esperada; centroide → su celda | 1 | — | — |
| 2 | **Lanzar AppEEARS** (SMAP point 01-01-2016…12-31-2025 + SRTM point; NDVI area por zona) | `task_id` en S3 `raw/appeears/tasks.json` | estado `queued` | 0.5 | 1, cuenta Earthdata | 1 tarea por zona; V0 con GWETROOT |
| 3 | `infra/data-stack.yaml`: buckets, Glue DB ×2, workgroup, SSM, secreto, roles, ECR, 4 Lambdas, 2 jobs Glue | pila `fieldshift-data` | `SELECT 1` en el workgroup; `aws lambda invoke` responde | 2 | perfil AWS | crear buckets y workgroup con CLI |
| 4 | Lambda `ingest_power` → raw JSON | ~10-15 JSON | segunda corrida = 0 llamadas (caché) | 1 | 1, 3 | Zarr `s3://nasa-power` |
| 5 | Lambda `ingest_soil` (zona, variable) → raw TIFF + tabla zonal | 32 Parquet en raw | arena+limo+arcilla 95-105 % | 2 | 1, 3 | COG/VRT ISRIC; tabla regional fija |
| 6 | `glue/lib/indicators.py` + pytest (py39) | funciones puras | series sintéticas; Ra vs el ejemplo 8 de FAO-56 | 2.5 | 1 | umbrales de `04_` |
| 7 | Job `silver_build` (power, soil, smap, ndvi) | silver Parquet + catálogo | rangos, unicidad, sin −999 | 2 | 4, 5, 6 | — |
| 8 | Job `gold_build`: gold + `CREATE OR REPLACE VIEW` + SSM | gold + 6 vistas | conteos; 36 decenas × 10 años por celda | 2.5 | 7 | — |
| 9 | `athena/queries/` + `docs/data_contract.md` (v0 sintético antes, v1 real) + `docs/data_quality.md` | docs y SQL | cada consulta corre con < 10 MB escaneados | 1.5 | 8 | — |
| 10 | Lambda `appeears_poll` → raw; rerun 7-8 con SMAP/SRTM (y NDVI en V1) | nueva versión | correlación pctl propio vs `sm_rootzone_pctl` > 0.8 (alerta) | 1.5 | 2, 8 | GWETROOT queda |

**Total ≈ 16.5 h.** Calendario: H6 AppEEARS lanzado · H8 infra + contrato v0 a BE · H10 POWER y suelo en raw · H13 silver · H15 **gold V0 en Athena** · H18-H22 SMAP · H26-H30 NDVI · H32 congelación.

**Ruta crítica**: 1 → 3 → 4 → 7 → 8 → vistas. En paralelo mientras AppEEARS procesa: 5, 6 y el contrato v0.

**Única excepción a "nada en laptop" (propuesta)**: enviar la tarea de AppEEARS **ahora** con un script de 20 líneas (solo un POST), porque la cola tarda horas y la Lambda tarda ~2 h en existir. El `task_id` se sube a S3 y desde ahí sigue la Lambda `appeears_poll`.

## 5. Borrador de `docs/data_contract.md`

Vistas (filtran la versión vigente por dentro; BE consulta `WHERE cell_id = ?`):

- `v_cells`: cell_id, zone_id, zone_name, lat, lon, geometry_wkt, cell_elev_m, power_cell_lat/lon, power_elev_m, climate_shared_by_n_cells (para `POST /v1/fields` y `OUT_OF_REGION`)
- `v_cell_profile`: cell_id, decade, frost_prob, frost_m2_prob, hot_prob_{30,32,35,38}, ws_prob, bare_prob, heavy_rain_prob, precip_p10/p50/p90, et0_p50, smp_p10/p50/p90, n_years, vulnerable, vulnerable_reasons
- `v_cell_indicators`: cell_id, year, decade + columnas de `indicators_decade` (con `frost_days_m2`, temperaturas ajustadas), precip_src, sm_src, complete
- `v_cell_year`: totales y máximos anuales, wind_max_ms, windy_days, source_flags
- `v_cell_soil`: cell_id, depth_cm, textura (+p05/p95), soc_g_kg, om_pct_est, nitrogen_g_kg, cec_cmol_kg, ph, bdod_kg_dm3, texture_class
- `v_sources`: source_id, nombre, organización, versión, URL, resolución, periodo, fecha de acceso, licencia, clase de dato

Secciones: convenciones (unidades en el nombre, NULL = sin dato, UTC) · cómo consultar (parametrizada, reuse de 60 min) · diccionario por columna (unidad, definición, umbral, fuente, clase, cuándo es NULL) · ejemplos `_illustrative` · limitaciones (zonal 9 km, clima ~55 km corregido por altura = estimación, sin P/K, ventana de 10 años) · qué cambio rompe el contrato.

## 6. Riesgos

| Riesgo | Señal | Mitigación |
|---|---|---|
| AppEEARS lento o rechaza | `queued` > 3 h / 4xx | 1 tarea por zona; V0 con GWETROOT |
| ISRIC caído | 5xx en > 3 coberturas | COG/VRT; tabla regional |
| Glue 3.9 incompatible | SyntaxError/ImportError | ruff py39; prueba local con `python3.9` en Docker |
| Imagen de Lambda falla (rasterio) | error al importar | wheels oficiales aarch64; si no, `ingest_soil` usa la imagen `ghcr` de GDAL |
| BE ve datos viejos | versión anterior tras publicar | reuse 60 min + aviso al publicar |
| Costo (100 USD) | Budget > 25 USD | Glue solo pythonshell 0.0625 DPU; límite de 1 GB en Athena; logs 7 días; sin VPC/NAT. Esperado < 5 USD |

## 7. Arranque inmediato (decidido: AppEEARS se envía desde la laptop)

**A. Earthdata, lo haces tú (5 min):**
1. Confirma el correo de verificación de Earthdata (sin eso, el login falla).
2. Abre https://appeears.earthdatacloud.nasa.gov → **Sign In** → entra con tu usuario Earthdata → acepta la autorización. Eso aprueba AppEEARS en tu cuenta.
3. (Para V1, opcional) En https://urs.earthdata.nasa.gov → *Applications → Authorized Apps → Approve More Applications*, aprueba "NASA GESDISC DATA ARCHIVE" (IMERG/GLDAS).
4. Crea `~/.netrc` en tu terminal (yo no veo la contraseña). En el prompt escribe:
   `! printf 'machine urs.earthdata.nasa.gov login TU_USUARIO password TU_PASSWORD\n' > ~/.netrc && chmod 600 ~/.netrc`

**B. AWS:** la región no depende del perfil: basta con pasar `--region us-west-2` en cada comando. El perfil `default` es un usuario IAM de la cuenta `<AWS_ACCOUNT_ID>` (región por defecto us-east-1). Solo necesito que confirmes:
1. Que la cuenta **<AWS_ACCOUNT_ID>** es la del equipo (o el nombre de otro perfil si TL usa otra cuenta).
2. Que el usuario IAM puede crear: CloudFormation, IAM (roles `fieldshift-*`), S3, Glue, Athena, Lambda, ECR, SSM, Secrets Manager y CloudWatch Logs. Si es AdministratorAccess, listo.
3. Que existe (o la creo yo) la alerta de AWS Budgets de 100 USD.

**C. Primeras acciones al aprobar:** paso 1 (zonas, malla, `points.csv`, pruebas) → script `scripts/appeears_submit_once.py` que envía SMAP+SRTM (point) y NDVI (area por zona) y sube los `task_id` a S3 → `docs/plan_datos.md` → paso 3 (pila).

Por coordinar (no bloquea): la hora de cierre del envío, quién es SCI y la ruta `docs/referencia/` → `docs/`.
