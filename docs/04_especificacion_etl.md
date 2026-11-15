# Field Shift — Especificación ETL (extracción, transformación e integración)

Nov 14, 2026 · @Guillermo Daniel Ortiz Aguilar

## Resumen y alcance

El ETL convierte 7 fuentes externas en **3 tablas que el motor consume**: `silver/*_daily` (clima y humedad por celda y día), `silver/soil` (suelo por celda y profundidad) y `gold/*` (indicadores por celda, año y decena). Corre fuera de línea en la laptop de DATA o en una máquina de AWS; la API nunca llama a la NASA durante la demo.

Este documento detalla **cómo** se ejecuta cada paso. El *qué* (fuentes, malla de 9 km, contratos de columnas) está en el documento de integración y no se repite aquí.

| Entra en el ETL de hoy | Queda fuera |
| --- | --- |
| POWER, SMAP L4, SoilGrids, catálogo FAO (V0) | HLS, Sentinel-2, ECOSTRESS, GEDI y los recursos solo de EE. UU. (CDL, SSURGO, PRISM, NASS, AMS) |
| IMERG diario (V0 opcional) | Proyecciones climáticas (V3) |
| MODIS NDVI, SRTM, GLDAS, FAO GAEZ, precios y calendarios SIAP (V1) | GRACE: opcional como contexto regional, un solo archivo |
| Estaciones SMN para validación (V1) | Cualquier dato del polígono del agricultor: se calcula en la API, no en el ETL |

## Flujo del ETL

Cada fuente produce su propia tabla silver; solo las series diarias (clima, humedad, lluvia, NDVI) se integran en una tabla de trabajo antes de calcular gold.

&#91;embedded content: flujo del ETL · 6 entradas, 6 tablas silver, 1 integración\]

El suelo y el catálogo no tienen dimensión de tiempo, así que el motor los lee directo de silver junto con gold.

## Extracción por fuente

Cada extractor escribe en `data/raw/<fuente>/` exactamente lo que respondió el servicio, sin tocarlo, junto con un `request.json` con los parámetros usados. Así se puede reprocesar silver sin volver a pedir nada.

### E1. POWER (`pipeline/extract_power.py`)

| Campo | Valor |
| --- | --- |
| Endpoint | `GET https://power.larc.nasa.gov/api/temporal/daily/point` |
| Autenticación | Ninguna |
| Parámetros | `parameters=T2M_MAX,T2M_MIN,T2M,PRECTOTCORR,ALLSKY_SFC_SW_DWN,RH2M,WS2M,GWETROOT` (máximo 20 por llamada), `community=AG`, `latitude`, `longitude`, `start=19810101`, `end=20251231`, `format=JSON` |
| Unidad de llamada | Una por **celda POWER** distinta, no por celda de 9 km |
| Límites | POWER pide una sola solicitud por celda y advierte que puede bloquear clientes que repiten la misma ubicación: guardar en caché y nunca reintentar en bucle. Pausa de 2 s entre llamadas |
| Espera | Segundos por llamada |
| Guarda | `raw/power/<lat>_<lon>.json` |
| Valor de relleno | `-999` |

### E2. SMAP L4 por AppEEARS (`pipeline/extract_appeears.py smap`)

| Campo | Valor |
| --- | --- |
| Base | `https://appeears.earthdatacloud.nasa.gov/api/` |
| Autenticación | `POST login` con usuario y contraseña de Earthdata (HTTP basic) → `token` con `expiration`; luego encabezado `Authorization: Bearer <token>` |
| Envío | `POST task` con `task_type: "point"`, fechas `MM-DD-YYYY` (`03-31-2015` a `12-31-2025`), capas de `SPL4SMGP.008` y una coordenada por celda con `id = cell_id` |
| Capas | Raíz y superficie. El nombre exacto se confirma con `GET product/SPL4SMGP.008` antes de enviar |
| Espera | `GET task/<task_id>` cada 60 s: `pending` → `queued` → `processing` → `done`. Puede tardar horas |
| Descarga | `GET bundle/<task_id>` lista los archivos (`file_id`, `file_name`, `sha256`); cada uno se baja con `GET bundle/<task_id>/<file_id>` |
| Guarda | `raw/appeears/smap/<task_id>/*.csv` y el `task_id` en `raw/appeears/tasks.json` para retomar si se cae la laptop |
| Columnas esperadas | `ID`, `Latitude`, `Longitude`, `Date` y una columna por capa con prefijo `SPL4SMGP_008_` |

### E3. MODIS NDVI por AppEEARS (`extract_appeears.py ndvi`, V1)

Mismo flujo que E2 con `task_type: "area"`, `geo` = FeatureCollection de las celdas, capas `MOD13Q1.061` `_250m_16_days_NDVI` y `_250m_16_days_pixel_reliability`, salida `{"format": {"type": "netcdf4"}, "projection": "geographic"}`, fechas `01-01-2015` a `12-31-2025`. Se lanza junto con E2 en la primera hora aunque sea V1, porque la cola no depende del equipo.

### E4. SoilGrids por WCS (`pipeline/extract_soil.py`)

| Campo | Valor |
| --- | --- |
| Endpoint | `http://maps.isric.org/mapserv?map=/map/<variable>.map`, WCS 2.0.1, `GetCoverage` |
| Autenticación | Ninguna |
| Cobertura | `<variable>_<profundidad>_<estadístico>`, por ejemplo `clay_0-5cm_mean`, `clay_0-5cm_Q0.05`, `clay_0-5cm_Q0.95` |
| Recorte | `subsets` X/Y en Homolosine (EPSG:152160) que cubren el piloto más 0.1° de margen |
| Volumen | 6 variables × 3 profundidades × 3 estadísticos = 54 GeoTIFF pequeños |
| Guarda | `raw/soil/<cobertura>.tif` |

### E5. IMERG diario (`pipeline/extract_imerg.py`, opcional)

| Campo | Valor |
| --- | --- |
| Producto | `GPM_3IMERGDF` versión 07 (Final, diario, 0.1°) |
| Autenticación | Earthdata con `earthaccess.login()` (lee `~/.netrc` o variables de entorno) |
| Búsqueda | `earthaccess.search_data(short_name, version, temporal, bounding_box)` |
| Lectura | `earthaccess.open()` por HTTPS y `xarray` recortando a la ventana; solo se guarda el recorte |
| Volumen | \~4,000 archivos (2015-2025); 4-8 hilos en paralelo |
| Guarda | `raw/imerg/<año>.nc` con todos los días del año ya recortados |

### E6. Catálogo de cultivos (`catalog/crops.yaml`, manual)

Lo escribe SCI a mano desde FAO EcoCrop y FAO-56: por cultivo, familia, ciclo en días, temperaturas letal, óptima y crítica, rango de pH, texturas aptas, Kc por etapa, leguminosa sí/no, valor forrajero (alto, medio, bajo) y la referencia de cada valor.

### E7. SIAP (V1, manual)

Superficie sembrada, calendario y precio medio rural por cultivo para los municipios del piloto, descargados del portal de SIAP como CSV. Alimentan el criterio de mercado y las plantillas de rotación actual.

### E8. GLDAS por "data rods" (`pipeline/extract_gldas.py`, V1)

| Campo | Valor |
| --- | --- |
| Producto | GLDAS Noah, 0.25°, cada 3 h, desde 2000 |
| Servicio | Hydrology Data Rods de GES DISC: serie de tiempo de una variable en un punto, en texto (ASCII) |
| Parámetros | `variable`, `location` (lat/lon), `startDate`, `endDate`, `type` (datos o gráfica). El patrón exacto de URL está en la página de Hydrology Data Rods de GES DISC; verificar si pide Earthdata |
| Variables | Humedad del suelo 0-10 cm y 10-40 cm, evapotranspiración |
| Unidad de llamada | Una por celda GLDAS distinta (\~28 km) y por variable |
| Guarda | `raw/gldas/<variable>_<lat>_<lon>.txt` |
| Para qué | Percentil de humedad de 2000 a 2014, antes de SMAP; ET de modelo para contrastar con ET0 |

### E9. FAO GAEZ v4 (`pipeline/extract_gaez.py`, V1)

Descarga manual desde el [portal de GAEZ](https://www.fao.org/land-water/resources/tools/databases/gaez/en) de la capa de aptitud agroclimática de cada cultivo del catálogo (temporal, insumos bajos o intermedios, clima histórico). El script solo recorta cada GeoTIFF al piloto y guarda `raw/gaez/<cultivo>.tif`.

### Recursos oficiales que no entran

CDL, SSURGO/WSS, PRISM, NASS, AMS, NWIS, OpenET, CoCoRaHS, NAIP, NLCD y LANDFIRE no cubren México. Si el equipo agrega una celda de validación en el sur de Texas (ver documento de integración), CDL y NASS serían E10 y E11.

## Transformación a silver

Cada transformador lee `raw/`, aplica los pasos en este orden y escribe un Parquet con el esquema del contrato: **leer → renombrar → nulos → unidades → calidad → asignar celda → agregar a día → validar → escribir**.

### T1. POWER → `silver/power_daily.parquet`

| Origen | Destino | Regla |
| --- | --- | --- |
| `T2M_MAX` | `tmax_c` | -999 → nulo |
| `T2M_MIN` | `tmin_c` | -999 → nulo |
| `T2M` | `tmean_c` | -999 → nulo |
| `PRECTOTCORR` | `precip_mm` | mm/día; negativo → nulo |
| `ALLSKY_SFC_SW_DWN` | `rad_mj_m2` | Ya en MJ/m²/día en comunidad AG (verificar en el encabezado de la respuesta) |
| `RH2M` | `rh_pct` | % |
| `WS2M` | `wind_ms` | m/s |
| `GWETROOT` | `gwetroot_frac` | Fracción 0-1, no son m³/m³ |

Asignación: cada `cell_id` hereda la serie de su `pkey` (celda POWER). Resultado: celdas × \~16,400 días.

### T2. SMAP → `silver/smap_daily.parquet`

1. Renombrar la columna de raíz a `sm_root_m3m3` y la de superficie a `sm_surf_m3m3`; `ID` es el `cell_id`.
2. `-9999` y valores fuera de 0-0.7 → nulo.
3. `Date` trae fecha y hora UTC de cada paso de 3 h: agrupar por `cell_id` y fecha → media diaria y `n_obs`.
4. Día con `n_obs` < 4 → conservar el valor pero marcar `low_obs = true`.

### T3. IMERG → `silver/imerg_daily.parquet`

1. Abrir `raw/imerg/<año>.nc`; la variable `precipitation` ya está en mm/día.
2. Para cada celda de 9 km, tomar el píxel de 0.1° más cercano a su centroide (V0); `n_pixels = 1`.
3. Negativos y valores de relleno → nulo.

### T4. NDVI → `silver/ndvi_16d.parquet` (V1)

1. Abrir el NetCDF de AppEEARS; aplicar el factor 0.0001 si el NDVI llega como entero.
2. Conservar píxeles con `pixel_reliability` 0 (bueno) o 1 (marginal); descartar 2 (nieve), 3 (nube) y -1 (relleno).
3. Asignar cada píxel a su celda con `cell_of(lon, lat)`; por celda y fecha: `ndvi_mean`, `ndvi_std`, `n_valid`.
4. Fecha con `n_valid` < 30 % de los píxeles de la celda → nulo.

### T5. SoilGrids → `silver/soil.parquet`

1. Abrir cada GeoTIFF con `rioxarray`; el valor de relleno del archivo → nulo.
2. Reproyectar a EPSG:6933 con remuestreo promedio, o transformar las coordenadas de los píxeles y asignarlos con `cell_of`.
3. Por celda y profundidad: media de `mean`; media de `Q0.05` y `Q0.95` como banda de incertidumbre.
4. Aplicar factores: arcilla, arena y limo ÷ 10 (→ %); pH ÷ 10; carbono orgánico ÷ 10 (→ g/kg); densidad ÷ 100 (→ kg/dm³).
5. Derivar `texture_class` (clase USDA a partir de arena, limo y arcilla) para las reglas de compatibilidad de FAO.

### T6. Catálogo y SIAP

`crops.yaml` se valida contra un esquema (pydantic): todo cultivo tiene familia, ciclo, temperaturas, pH y referencia. SIAP se normaliza a `cultivo × municipio × año` con superficie (ha), rendimiento (t/ha) y precio (MXN/t), y los nombres de cultivo se mapean a los `id` de `crops.yaml`.

## Integración

La integración produce una sola tabla de trabajo, `work/daily_merged.parquet` (`cell_id × date`), de la que sale gold. Se une siempre por `cell_id` y `date` con *left join* sobre el calendario completo: así los días faltantes aparecen como nulos y no desaparecen.

1. **Esqueleto**: todas las combinaciones `cell_id × date` de 1981-01-01 a 2025-12-31.
2. **+ POWER**: todas las columnas de T1.
3. **+ SMAP**: `sm_root_m3m3`, `sm_surf_m3m3`, `low_obs` (nulo antes de 2015-03-31).
4. **+ IMERG**: `precip_imerg_mm`.
5. **+ NDVI**: `ndvi_mean` en la fecha de inicio de cada compuesto; para el día a día se interpola linealmente entre compuestos solo si la distancia es ≤ 32 días.
6. **Suelo** no se une por día: queda en `silver/soil` y el motor lo lee por `cell_id`.

### Precedencia cuando dos fuentes miden lo mismo

| Variable de trabajo | Primera opción | Si falta | Columna de procedencia |
| --- | --- | --- | --- |
| `precip` | IMERG (desde 2001) | POWER `precip_mm` | `precip_src` |
| `soil_moisture` | SMAP `sm_root_m3m3` (desde 2015) | Percentil de POWER `gwetroot_frac` | `sm_src` |
| `temperature` | POWER | — | — |
| `cover` | NDVI observado | Calendario simulado de la rotación (en el motor) | `cover_src` |

Nunca se mezclan unidades: cuando la humedad cae a POWER, el motor usa **percentiles** (posición dentro de la propia serie), que sí son comparables entre SMAP y `GWETROOT`; los valores absolutos no lo son.

### Huecos

| Caso | Regla |
| --- | --- |
| 1-2 días seguidos sin dato | Interpolación lineal en temperatura y humedad; lluvia queda nula (no se inventa lluvia) |
| 3 o más días | Se deja nulo |
| Decena con > 30 % de nulos en una variable | El indicador de esa decena es nulo y `complete = false` |
| Fuente completa ausente para una celda | Se usa la fuente de respaldo de la tabla de precedencia y se registra en `data_gaps` del manifest |

## Gold: definición de indicadores

Cada indicador se calcula por `cell_id × year × decade` sobre `work/daily_merged`. Los umbrales viven en `config/thresholds.yaml` (valores iniciales abajo) y se copian al manifest en cada corrida. Son parámetros de diseño, no hechos científicos.

| Indicador | Columna gold | Definición por decena | Umbral inicial | Fuente |
| --- | --- | --- | --- | --- |
| Días de helada | `frost_days` | Días con `tmin_c` < umbral | 0 °C | POWER |
| Días calurosos | `hot_days_35` | Días con `tmax_c` > umbral | 35 °C | POWER |
| Lluvia | `precip_mm` | Suma de `precip` | — | IMERG o POWER |
| ET de referencia | `et0_mm` | Suma de ET0 Hargreaves-Samani diaria | — | POWER |
| Balance hídrico | `p_minus_et0_mm` | `precip_mm` − `et0_mm` | — | Derivado |
| Lluvia intensa | `heavy_rain_days` | Días con `precip` > umbral | 25 mm | IMERG o POWER |
| Racha seca | `dry_spell_max_d` | Máxima secuencia de días con `precip` < umbral, contando desde la decena anterior | 1 mm | IMERG o POWER |
| Percentil de humedad | `smp_mean` | Media del percentil diario de `soil_moisture` dentro de la misma celda y decena, sobre todos los años disponibles | — | SMAP o POWER |
| Estrés hídrico | `ws_days` | Días con percentil de humedad < umbral | 20 | SMAP o POWER |
| Suelo descubierto | `bare_obs` | 1 si `ndvi_mean` < umbral en la decena | 0.25 | MODIS |

ET0 por Hargreaves-Samani (FAO-56), con temperaturas en °C y Ra convertida a mm/día (× 0.408):

```latex
ET_0 = 0.0023 \cdot 0.408 R_a \cdot (T_{mean} + 17.8) \cdot \sqrt{T_{max} - T_{min}}
```

Ra es la radiación extraterrestre (MJ/m²/día) por latitud φ y día del año J, con Gsc = 0.0820, dr = 1 + 0.033 cos(2πJ/365), δ = 0.409 sin(2πJ/365 − 1.39) y ωs = arccos(−tan φ tan δ):

```latex
R_a = \frac{24 \cdot 60}{\pi} G_{sc} \, d_r \left[ \omega_s \sin\varphi \sin\delta + \cos\varphi \cos\delta \sin\omega_s \right]
```

### Climatología (`gold/climatology_decade`)

Por `cell_id × decade`, sobre los años con `complete = true`:

- `frost_prob`, `hot_prob`, `ws_prob`, `heavy_rain_prob` = fracción de años en que el conteo de la decena fue ≥ 1.
- `precip_p10/p50/p90`, `smp_p10/p50/p90` = percentiles entre años.
- `n_years` = años que entraron. Ventana: POWER 1991-2025; IMERG 2001-2025; SMAP 2015-2025.

### Decenas vulnerables

Una decena es vulnerable si `ws_prob`, `hot_prob`, `frost_prob` o (`bare_prob` × `heavy_rain_prob`) supera el percentil 75 de esa misma probabilidad en las 36 decenas de la celda. Es la regla del documento maestro, más la helada.

## Orquestación

Un solo punto de entrada, `python -m pipeline <paso>`, con un `Makefile` encima. Sin orquestador externo: el volumen es pequeño y la ejecución es manual durante el hackathon.

```bash
make cells           # E0  malla → data/precomputed/cells.parquet
make launch          # E2+E3  envía tareas AppEEARS y guarda task_id
make power soil      # E1, E4  + T1, T5
make imerg           # E5 + T3 (segundo plano, opcional)
make appeears-pull   # revisa estado; si done, descarga + T2, T4
make integrate gold  # integración + indicadores
make check           # pruebas de datos + manifest
```

### Estructura

```
pipeline/
  __main__.py        # CLI: python -m pipeline <paso>
  grid.py            # cell_of, cells_in_bbox
  extract/{power,appeears,soil,imerg}.py
  transform/{power,smap,imerg,ndvi,soil}.py
  integrate.py
  gold.py            # usa las funciones puras de SCI (backend/app/engine/indicators.py)
  checks.py
config/
  pilot.yaml         # bbox, periodo, lista de variables
  thresholds.yaml    # umbrales de gold
data/
  raw/               # fuera de git (.gitignore)
  work/              # fuera de git
  precomputed/{cells.parquet, silver/, gold/, manifest.json}   # en git
```

### Reglas de ejecución

- **Idempotente**: cada paso revisa si su salida existe y su `request.json` coincide; si sí, no hace nada. `--force` rehace.
- **Retomable**: los `task_id` de AppEEARS se guardan en `raw/appeears/tasks.json`; si se cierra la laptop, `make appeears-pull` continúa.
- **Secretos**: usuario y contraseña de Earthdata solo en `~/.netrc` o en variables `EARTHDATA_USERNAME` / `EARTHDATA_PASSWORD`. Nunca en el repo ni en `request.json`.
- **Logs**: una línea JSON por paso con fuente, filas escritas, nulos por columna, duración y advertencias, en `data/work/pipeline.log`.
- **Reintentos**: 3 intentos con espera creciente solo para errores de red (5xx, timeout). Nunca en errores 4xx: se detiene y se revisa.
- **Una sola persona ejecuta**: DATA es la única que corre el pipeline y sube `data/precomputed/`; los demás solo leen.

### Si después se mueve a AWS

Los mismos scripts corren en una instancia en us-west-2 sin cambios de código. Solo cambian dos cosas: `data/precomputed/` se sube a un bucket propio, e IMERG puede leerse directo de S3 con `earthaccess`, que renueva solo las credenciales temporales de 1 hora.

## Pruebas y criterios de aceptación

Una etapa está terminada cuando pasa su prueba en `make check`; sin eso, BE y SCI no la consumen.

| Etapa | Prueba automática | Criterio de aceptación |
| --- | --- | --- |
| Malla | 3 coordenadas conocidas caen en el `cell_id` esperado; el centroide de cada celda vuelve a su propia celda | `cells.parquet` con 10-20 celdas, visible en el mapa |
| E1/T1 POWER | Una fila por celda y día de 1981 a 2025; Tmax ≥ Tmin; sin -999 | Unidades verificadas contra el encabezado de la respuesta |
| E2/T2 SMAP | Humedad en 0-0.7; `n_obs` ≤ 8; sin -9999 | Serie diaria 2015-2025 para todas las celdas o plan B activado |
| E4/T5 Suelo | Arena + limo + arcilla entre 95 % y 105 %; pH entre 3 y 10 | Cada celda con 3 profundidades y banda P05-P95 |
| E5/T3 IMERG | Correlación mensual con POWER > 0.6 (umbral de alerta, no de bloqueo) | Si no termina a H10, `precip_src = power` en todo gold |
| Integración | Número de filas = celdas × días del calendario; procedencia nunca nula cuando el valor existe | `work/daily_merged.parquet` sin duplicados |
| Gold | Serie sintética: 5 días con Tmax = 36 °C → `hot_days_35` = 5; decena sin lluvia → `dry_spell_max_d` ≥ 10 | Indicadores idénticos a los de SCI sobre los mismos datos |
| Manifest | Cada archivo listado con `sha256` correcto | `/health` muestra la versión de datos |

### Validaciones científicas (V1, informan, no bloquean)

- Lluvia y temperatura de POWER e IMERG contra una estación del SMN dentro del piloto: correlación y sesgo mensual.
- Humedad SMAP contra NDVI de la misma celda: el NDVI debe responder a la humedad con semanas de retraso.
- Un año seco documentado en el noreste debe salir con `ws_prob` alto en las decenas de siembra.

## Fuentes

- [NASA POWER: API diaria (parámetros y límites)](https://power.larc.nasa.gov/docs/services/api/temporal/daily/)
- [NASA POWER: metodología](https://power.larc.nasa.gov/docs/methodology/)
- [NASA POWER en AWS Open Data](https://registry.opendata.aws/nasa-power/)
- [Earthdata Cloud Cookbook: AppEEARS por API](https://nasa-openscapes.github.io/earthdata-cloud-cookbook/external/appeears_csv_cloud_access.html)
- [Earthdata: SPL4SMGP.008 en AppEEARS](https://www.earthdata.nasa.gov/data/alerts-outages/new-versions-smap-level-4-products-now-available-appeears)
- [NSIDC: SMAP L4 SPL4SMGP](https://nsidc.org/data/spl4smgp)
- [GPM\_3IMERGDF V07 en AWS Open Data](https://registry.opendata.aws/nasa-gpm3imergdf/)
- [GES DISC: credenciales S3 temporales](https://data.gesdisc.earthdata.nasa.gov/s3credentialsREADME)
- [ISRIC: SoilGrids WCS desde Python](https://docs.isric.org/globaldata/soilgrids/WCS_from_Python.html)
- [ISRIC: acceso a SoilGrids y estado de la API REST](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_02.html)

* [Earthdata: Data Rods for Hydrology (GLDAS, NLDAS)](https://www.earthdata.nasa.gov/learn/articles/data-rods-for-hydrology)
* [FAO: GAEZ](https://www.fao.org/land-water/resources/tools/databases/gaez/en)
