# Field Shift — Integración de fuentes de datos

Nov 14, 2026 · @Guillermo Daniel Ortiz Aguilar

## Resumen

Todas las fuentes se reducen a una sola malla: la **celda SMAP EASE-Grid 2.0 de 9 km**. Cada fuente se extrae solo para las 10-20 celdas del piloto (noreste de México) y se guarda como Parquet pequeño en `data/precomputed/`. No se copia ningún dato crudo de la NASA: se lee donde vive (API, AppEEARS, WCS o S3 público) y se conserva solo lo extraído.

| Capa | Qué contiene | Dónde vive | Tamaño esperado |
| --- | --- | --- | --- |
| Bronze | Respuesta tal cual de cada servicio (CSV de AppEEARS, JSON de POWER, GeoTIFF de WCS) | `data/raw/` local, fuera del repo | Decenas de MB |
| Silver | Una tabla por fuente: `cell_id × fecha × variables`, unidades limpias | `data/precomputed/silver/*.parquet` | < 20 MB |
| Gold | Indicadores por `cell_id × año × decena` (calor, helada, balance, estrés hídrico, suelo descubierto) | `data/precomputed/gold/*.parquet` | < 5 MB |

Fuentes V0, en orden de prioridad:

1. **NASA POWER**: temperatura, lluvia, radiación, humedad de raíz de respaldo. API sin cuenta.
2. **SMAP L4** (humedad de raíz): vía **AppEEARS por puntos**, no descarga de archivos. Plan B: `GWETROOT` de POWER.
3. **SoilGrids**: recorte WCS único de la región (la API REST está pausada).
4. **Catálogo FAO** (EcoCrop + Kc FAO-56): tabla curada por SCI.
5. **GPM IMERG** diario: opcional en V0; si no llega a H10, se usa `PRECTOTCORR` de POWER.
6. **MODIS NDVI** (V1): vía AppEEARS, misma solicitud que SMAP.

Agregado frente al documento maestro: indicador de **riesgo de helada** (Tmin < 0 °C por decena) desde POWER, porque el reto lo pide explícitamente.

## Conceptos: grilla, formatos y "aplanar"

Una **grilla (ráster)** es una cuadrícula sobre el mapa donde cada celda guarda un número (temperatura, lluvia, humedad). La **resolución** es el tamaño de cada celda: "9 km" significa que todo lo que cae dentro de ese cuadro de 9 × 9 km comparte un solo valor. Si el satélite repite la cuadrícula cada día, se obtiene un **cubo**: tiempo × latitud × longitud.

| Formato | Qué es | Fuente del proyecto | Se abre con |
| --- | --- | --- | --- |
| JSON / CSV | Tabla de texto | POWER (API), AppEEARS (salida) | `pandas` |
| HDF5 | Contenedor binario con varias grillas y metadatos dentro | SMAP L4, IMERG cada 30 min | `xarray` / `h5py` |
| NetCDF4 | HDF5 con convenciones para clima (nombres, unidades, coordenadas) | IMERG diario, GRACE, POWER | `xarray` |
| HDF4 | Versión antigua de HDF, más difícil de leer | MODIS | Se evita: AppEEARS lo entrega en CSV |
| GeoTIFF / COG | Imagen con coordenadas; COG permite leer solo un pedazo desde la nube | SoilGrids (WCS), SRTM, HLS | `rioxarray` |
| Zarr | Cubo partido en miles de bloques en una carpeta; ideal para S3 | POWER en `s3://nasa-power` | `xarray` |

**Proyección** = cómo se acomoda la cuadrícula sobre la Tierra. POWER e IMERG usan lat/lon normal. SMAP usa **EASE-Grid 2.0**, MODIS sinusoidal y SoilGrids Homolosine: hay que convertir a lat/lon o usar las coordenadas que trae el archivo.

**Aplanar** = convertir el cubo en una tabla `fecha | cell_id | lat | lon | valor`. El código es corto (`ds.sel(...).to_dataframe()`); lo difícil son cuatro trampas por fuente:

- **Factor de escala**: el valor guardado (6500) no es el real (0.65).
- **Valor de relleno**: `-9999` significa "sin dato" y se vuelve nulo.
- **Banderas de calidad**: píxeles con nubes o mala calidad se descartan.
- **Volumen**: aplanar todo México genera miles de millones de filas; por eso solo se extraen las celdas del piloto.

## Ficha por fuente

Todas son gratuitas. Solo hace falta **una cuenta Earthdata Login** (sirve para AppEEARS, SMAP, IMERG y MODIS); POWER y SoilGrids no piden cuenta.

### Qué es cada fuente

| Fuente (producto) | Organización | Variables que usamos | Resolución | Periodo | Latencia | Fase |
| --- | --- | --- | --- | --- | --- | --- |
| [NASA POWER](https://power.larc.nasa.gov/docs/methodology/) (comunidad AG, diario) | NASA LaRC; meteorología del modelo MERRA-2 | `T2M_MAX`, `T2M_MIN`, `T2M`, `PRECTOTCORR`, `ALLSKY_SFC_SW_DWN`, `RH2M`, `WS2M`, `GWETROOT` | ½° × ⅝° (\~55 × 63 km) meteorología; 1° radiación | Desde 1981 (radiación desde 1984) | 2-3 días | V0 |
| [SMAP L4](https://nsidc.org/data/spl4smgp) (`SPL4SMGP.008`) | NASA JPL/GSFC; NSIDC DAAC | `sm_rootzone` (0-100 cm), `sm_surface` (0-5 cm) | 9 km, EASE-Grid 2.0; cada 3 h | Desde mar 2015 | Días | V0 |
| [GPM IMERG Final](https://registry.opendata.aws/nasa-gpm3imergdf/) (`GPM_3IMERGDF` V07, diario) | NASA GSFC; GES DISC | `precipitation` (mm/día) | 0.1° (\~10 km) | Desde 1998 | \~3.5 meses (Final) | V0 opcional |
| MODIS NDVI (`MOD13Q1.061`) | NASA; LP DAAC | `NDVI`, `pixel_reliability` | 250 m; compuesto de 16 días | Desde 2000 | \~2 semanas | V1 |
| [SoilGrids 2.0](https://docs.isric.org/globaldata/soilgrids/wcs.html) | ISRIC (no NASA), CC BY 4.0 | `clay`, `sand`, `silt`, `soc`, `phh2o`, `bdod` en 6 profundidades; media y cuantiles Q0.05/Q0.5/Q0.95 | 250 m, Homolosine | Estático | — | V0 |
| FAO EcoCrop + FAO-56 | FAO | Rangos de temperatura, lluvia, pH, ciclo; Kc por etapa | Tabla | Estático | — | V0 (curado por SCI) |
| SRTM (`SRTMGL1`) | NASA/NGA; LP DAAC | Elevación → pendiente | 30 m | Estático (2000) | — | V1 |
| Estaciones SMN/CONAGUA | Gobierno de México | Tmax, Tmin, lluvia diaria | Punto | Variable | — | Validación |

HLS, ECOSTRESS y GRACE quedan fuera de la integración de hoy (V2-V3). MODIS se apaga en 2027; la continuidad sería VIIRS (`VNP13A1`), disponible por la misma vía.

### Cómo se obtiene cada una

| Fuente | Método elegido | Cuenta | Lo que recibimos | ¿S3 directo? | Complejidad silver | Plan B |
| --- | --- | --- | --- | --- | --- | --- |
| POWER | API REST diaria por punto (una llamada por celda, 1981-hoy) | Ninguna | JSON o CSV | Sí, público y sin cuenta: `s3://nasa-power` (Zarr, us-west-2) | Muy baja | Ninguno necesario |
| SMAP L4 | **AppEEARS, solicitud por puntos** con los centroides de las celdas | Earthdata | CSV ya aplanado: fecha, punto, variable | Sí, pero solo desde us-west-2 con credenciales de 1 h; 8 archivos HDF5 globales por día: no conviene | Baja con AppEEARS (alta si se leen los HDF5) | `GWETROOT` de POWER (humedad relativa 0-1, celda de \~55 km) |
| IMERG | OPeNDAP o Harmony vía `earthaccess`, recortado a la región | Earthdata | NetCDF pequeño por día o por año | Sí, `gesdisc-cumulus-prod-protected` (us-west-2, acceso controlado) | Media | `PRECTOTCORR` de POWER |
| MODIS NDVI | AppEEARS, misma solicitud de puntos que SMAP | Earthdata | CSV con NDVI ya escalado y banda de calidad | Sí, pero HDF4 en mosaicos sinusoidales: no conviene | Baja con AppEEARS | Omitir la capa y anunciarlo |
| SoilGrids | WCS 2.0.1 (`maps.isric.org/mapserv?map=/map/<variable>.map`), un recorte de la región por variable y profundidad | Ninguna | GeoTIFF en Homolosine (EPSG:152160) | No (servidor de ISRIC) | Baja | Tabla regional fija declarada |
| FAO | Descarga y curaduría manual | Ninguna | CSV/YAML propio | — | Manual | — |
| SRTM | AppEEARS por área (GeoTIFF) | Earthdata | GeoTIFF | Sí | Baja (estático) | Sin pendiente; índice de erosión sin ese factor |

La API REST de SoilGrids está [pausada sin fecha de regreso](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_02.html); no la usen. El acceso S3 directo a Earthdata Cloud solo funciona desde AWS us-west-2 y con [credenciales que duran 1 hora](https://data.gesdisc.earthdata.nasa.gov/s3credentialsREADME): desde laptops se usa HTTPS, OPeNDAP o AppEEARS.

## Recursos oficiales del reto

De los 24 recursos que lista la página del reto, **13 solo cubren Estados Unidos o Norteamérica sin México**. Para un piloto en el noreste de México, los que suman algo son GLDAS, FAO GAEZ, ERA5 y Sentinel-2; los demás se reemplazan por su equivalente mexicano o no aplican.

### Globales: aplican al piloto en México

| Recurso | Qué aporta | Resolución y periodo | Decisión |
| --- | --- | --- | --- |
| SMAP, GPM IMERG, MODIS/VIIRS, NASA POWER, SRTM | Ya integrados (ver fichas) | — | Sin cambio |
| [GLDAS](https://www.earthdata.nasa.gov/learn/articles/data-rods-for-hydrology) (NASA) | Humedad del suelo por capas y evapotranspiración de modelo, desde 2000; se pide por punto como serie de tiempo ("data rods") | 0.25° (\~28 km), cada 3 h | **V1**: alarga la humedad del suelo a 2000-2025 (SMAP empieza en 2015) y da ET de modelo para contrastar con la ET0 calculada |
| [FAO GAEZ v4](https://www.fao.org/land-water/resources/tools/databases/gaez/en) | Aptitud agroclimática y rendimiento alcanzable para hasta 280 cultivos, con escenarios climáticos | Grilla global (resolución a verificar en el portal) | **V1**: valida las reglas duras del catálogo; si GAEZ marca un cultivo como no apto en la celda, se muestra como advertencia |
| ERA5 / ERA5-Land (ECMWF) | Clima horario de reanálisis | \~0.1° en ERA5-Land, desde 1950 | Solo respaldo: requiere cuenta de Copernicus y duplica a POWER |
| Sentinel-2 (ESA) | NDVI de 10-20 m | Cada \~5 días, desde 2015 | **V2**, igual que HLS (que ya armoniza Landsat y Sentinel-2) |
| Landsat | NDVI de 30 m | Desde los años 80 | V2 vía HLS |
| ECOSTRESS | Temperatura de superficie y ET a \~70 m | Pasadas irregulares, desde 2018 | V3 |
| GEDI | Estructura del dosel y biomasa | Huellas de 25 m | No aplica a cultivos anuales; se justifica en el README |

### Solo Estados Unidos: equivalente para México

| Recurso oficial | Cobertura | Equivalente en México |
| --- | --- | --- |
| USDA Cropland Data Layer (CDL) | EE. UU. | SIAP (superficie sembrada por municipio); no hay capa de cultivos a 30 m |
| NRCS Web Soil Survey, SSURGO/STATSGO2 | EE. UU. | SoilGrids (ya integrado) + cartas edafológicas de INEGI |
| PRISM | EE. UU. | Estaciones del SMN (CLICOM) |
| USDA NASS QuickStats | EE. UU. | SIAP: rendimientos y producción por municipio |
| USDA AMS Market News | EE. UU. | SIAP (precio medio rural) y SNIIM (precios de mercado) |
| USGS NWIS | EE. UU. | CONAGUA: disponibilidad de acuíferos |
| NLDAS | Norteamérica, 25-53°N | Su borde sur toca el norte de México; verificar si cubre las celdas del piloto, si no, GLDAS |
| CoCoRaHS | EE. UU., Canadá y Bahamas (no México) | Estaciones del SMN |
| OpenET | Oeste de EE. UU. | ET0 calculada + GLDAS |
| NAIP, NLCD, LANDFIRE, USDA Ag Data Commons | EE. UU. | INEGI uso de suelo y vegetación (contexto); no se integra en V0-V1 |

### Decisión abierta: ¿piloto en México o en el sur de Texas?

Los recursos de EE. UU. resuelven las dos debilidades más grandes del documento maestro: **no tener datos de rendimiento** (NASS QuickStats los da por condado) y **no conocer rotaciones reales** (CDL muestra qué se sembró cada año en cada píxel de 30 m, así que se pueden extraer secuencias reales). El sur de Texas tiene clima y cultivos parecidos a los de Tamaulipas (sorgo y algodón de temporal).

| Criterio | Noreste de México | Sur de Texas |
| --- | --- | --- |
| Datos NASA globales | Igual | Igual |
| Rotaciones reales observadas | No (solo estadística municipal de SIAP) | Sí, con CDL año por año |
| Rendimientos para calibrar | Municipales (SIAP) | Por condado (NASS) |
| Suelo de campo | SoilGrids, 250 m | SSURGO, nivel de campo |
| Clima de alta calidad | Estaciones dispersas | PRISM, 4 km |
| Local Impact y conocimiento del equipo | Alto | Menor |
| Trabajo adicional | Ninguno | Conectores nuevos (CDL, SSURGO, NASS): 6-10 h-persona estimadas |

Una opción intermedia: piloto principal en México y una celda de validación en el sur de Texas para comparar las rotaciones propuestas contra las observadas en CDL. Decidido el 14 de noviembre: se adopta esta opción intermedia como paso posterior de validación (V1-V2); el MVP se construye solo con el piloto en México.

## Malla común y armonización

La celda es la de SMAP: **EASE-Grid 2.0 global de 9 km** (EPSG:6933, 3856 columnas × 1624 filas, lado de 9008.055 m). El `cell_id` se forma con fila y columna, por ejemplo `E9_r0512_c0921`, y se calcula una sola vez en DATA-003 a partir de las coordenadas del piloto. Verifiquen las constantes de la malla contra las coordenadas que trae un archivo o CSV de SMAP antes de congelar el contrato.

### Regla espacial por fuente

| Fuente | Resolución nativa | Cómo llega a la celda de 9 km | Se guarda además |
| --- | --- | --- | --- |
| POWER | \~55 km | La celda POWER que contiene el centroide; varias celdas de 9 km comparten valor | `power_cell` (lat/lon de la celda POWER) |
| SMAP L4 | 9 km | Valor directo: AppEEARS devuelve el píxel que contiene el centroide | — |
| IMERG | \~10 km | Vecino más cercano al centroide en V0; media de los píxeles cuyo centro cae en la celda en V1 | `n_pixels` |
| MODIS NDVI | 250 m | Media y desviación de los píxeles válidos dentro de la celda (solicitud por área en AppEEARS) | `ndvi_std`, `n_valid` |
| SoilGrids | 250 m | Media zonal de los píxeles dentro de la celda, tras reproyectar | P10/P90 de la celda; stats dentro del polígono del agricultor |

Un solo píxel de 250 m no representa 9 km, por eso NDVI y suelo usan estadística zonal y no un punto. La desviación estándar alimenta la etiqueta de confianza espacial del documento maestro.

### Regla temporal

1. Todo se lleva a **día en UTC** en silver: SMAP cada 3 h → media diaria; MODIS de 16 días → fecha de inicio del compuesto.
2. Gold agrega a **decena** (días 1-10, 11-20, 21-fin de mes; 36 por año) y a **año**.
3. Ventanas: clima normal con POWER 1991-2025; lluvia IMERG 2001-2025; humedad SMAP 2015-2025. Toda comparación entre fuentes usa solo 2015-2025, el periodo común.
4. Los años incompletos (2015 empieza en marzo, 2026 en curso) se marcan con `complete_year = false` y no entran a percentiles.

### Unidades en silver

| Variable | Unidad final | Conversión desde la fuente |
| --- | --- | --- |
| Temperatura | °C | POWER ya entrega °C |
| Lluvia | mm/día | POWER e IMERG diario ya en mm/día |
| Humedad de raíz | m³/m³ | SMAP directo; `GWETROOT` es fracción 0-1 y va en otra columna, no se mezcla |
| NDVI | -1 a 1 | Si llega como entero, × 0.0001 |
| Arcilla, arena, limo | % | SoilGrids g/kg ÷ 10 |
| pH | pH | SoilGrids pH×10 ÷ 10 |
| Carbono orgánico | g/kg | SoilGrids dg/kg ÷ 10 |
| Densidad aparente | kg/dm³ | SoilGrids cg/cm³ ÷ 100 |

Los factores de SoilGrids vienen de su documentación de unidades; DATA-001 los confirma antes de H6.

## Esquemas silver y gold

Estos archivos son el contrato entre DATA, SCI y BE: se congelan en H2 y DATA entrega primero un archivo sintético con las mismas columnas. Todas las fechas son `date` en UTC; ningún valor de relleno (`-9999`) llega a silver: se vuelve nulo.

### Silver (diario, por celda)

| Archivo | Clave | Columnas (unidad) |
| --- | --- | --- |
| `cells.parquet` | `cell_id` | `row`, `col`, `lat`, `lon` (centroide), `geometry_wkt`, `power_cell_lat`, `power_cell_lon` |
| `silver/power_daily.parquet` | `cell_id`, `date` | `tmax_c`, `tmin_c`, `tmean_c`, `precip_mm`, `rad_mj_m2`, `rh_pct`, `wind_ms`, `gwetroot_frac` |
| `silver/smap_daily.parquet` | `cell_id`, `date` | `sm_root_m3m3`, `sm_surf_m3m3`, `n_obs` (de 8 posibles) |
| `silver/imerg_daily.parquet` | `cell_id`, `date` | `precip_mm`, `n_pixels` |
| `silver/ndvi_16d.parquet` | `cell_id`, `date` | `ndvi_mean`, `ndvi_std`, `n_valid` |
| `silver/soil.parquet` | `cell_id`, `depth_cm` | `clay_pct`, `sand_pct`, `silt_pct`, `soc_g_kg`, `ph`, `bdod_kg_dm3`; cada una con `_p05` y `_p95` |

### Gold (indicadores)

| Archivo | Clave | Columnas |
| --- | --- | --- |
| `gold/indicators_decade.parquet` | `cell_id`, `year`, `decade` (1-36) | `tmax_mean`, `tmin_mean`, `frost_days`, `hot_days_35`, `precip_mm`, `et0_mm`, `p_minus_et0_mm`, `heavy_rain_days`, `dry_spell_max_d`, `smp_mean` (percentil 0-100), `ws_days`, `ndvi_mean`, `complete` |
| `gold/climatology_decade.parquet` | `cell_id`, `decade` | `frost_prob`, `hot_prob`, `ws_prob`, `bare_prob`, `heavy_rain_prob`, `precip_p10/p50/p90`, `smp_p10/p50/p90`, `n_years` |
| `gold/indicators_year.parquet` | `cell_id`, `year` | Totales y máximos anuales de las mismas variables, más `source_flags` |

Decisiones que evitan retrabajo:

- Los indicadores que dependen del cultivo (días sobre el umbral crítico de cada cultivo, suelo descubierto simulado por la rotación) **no** se precalculan: el motor los calcula en tiempo real sobre `silver/power_daily` y `silver/smap_daily`, que pesan pocos MB para 20 celdas.
- `hot_days_35`, `ws_days` (percentil < 20), `heavy_rain_days` (> 25 mm) y NDVI < 0.25 usan umbrales de `thresholds.yaml`; gold guarda el umbral usado en el manifest.
- Si la lluvia de IMERG existe, gold la usa y marca `precip_source = imerg`; si no, usa POWER y marca `power`.

## Pipeline paso a paso

Orden de ejecución: malla → lanzar AppEEARS (tarda horas, va primero) → POWER → SoilGrids → IMERG → descargar AppEEARS → gold. Un script por paso en `pipeline/`, cada uno idempotente: si el Parquet existe, no lo vuelve a pedir. Los ejemplos son esqueletos para arrancar; los nombres de capas y constantes marcados con "verificar" se confirman con la primera respuesta real.

Dependencias: `requests pandas pyarrow numpy pyproj xarray h5netcdf rioxarray earthaccess owslib`.

### 0. Malla de celdas (DATA-003)

```python
import numpy as np, pandas as pd
from pyproj import Transformer

# EASE-Grid 2.0 global 9 km (verificar contra coordenadas de SMAP)
RES, X0, Y0 = 9008.055210146, -17367530.44516138, 7314540.830638
to_ease = Transformer.from_crs(4326, 6933, always_xy=True)
to_ll = Transformer.from_crs(6933, 4326, always_xy=True)

def cell_of(lon, lat):
    x, y = to_ease.transform(lon, lat)
    return int((Y0 - y) // RES), int((x - X0) // RES)

def cells_in_bbox(lon_min, lat_min, lon_max, lat_max):
    r0, c0 = cell_of(lon_min, lat_max)
    r1, c1 = cell_of(lon_max, lat_min)
    rows = []
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            lon, lat = to_ll.transform(X0 + (c + .5) * RES, Y0 - (r + .5) * RES)
            rows.append(dict(cell_id=f"E9_r{r:04d}_c{c:04d}", row=r, col=c, lat=lat, lon=lon))
    return pd.DataFrame(rows)
```

Un rectángulo de \~40 × 40 km da unas 20 celdas. Eligan el rectángulo con SCI.

### 1. AppEEARS: SMAP L4 y NDVI (DATA-004, DATA-008)

Se lanza en la primera hora porque AppEEARS procesa en cola. SMAP va por **puntos** (un centroide por celda); NDVI por **área** (los polígonos de las celdas) para poder promediar los píxeles de 250 m.

```python
import requests
API = "https://appeears.earthdatacloud.nasa.gov/api"
token = requests.post(f"{API}/login", auth=(USER, PASS)).json()["token"]
H = {"Authorization": f"Bearer {token}"}

# Ver nombres exactos de capas antes de pedir (verificar):
# requests.get(f"{API}/product/SPL4SMGP.008").json()

task = {
  "task_type": "point",
  "task_name": "fieldshift_smap",
  "params": {
    "dates": [{"startDate": "03-31-2015", "endDate": "12-31-2025"}],
    "layers": [
      {"product": "SPL4SMGP.008", "layer": "Geophysical_Data_sm_rootzone"},
      {"product": "SPL4SMGP.008", "layer": "Geophysical_Data_sm_surface"}],
    "coordinates": [{"id": r.cell_id, "latitude": r.lat, "longitude": r.lon}
                    for r in cells.itertuples()]}}
task_id = requests.post(f"{API}/task", json=task, headers=H).json()["task_id"]
# Consultar: GET {API}/status/{task_id}; al terminar: GET {API}/bundle/{task_id}
```

Para NDVI: `task_type: "area"`, capas `MOD13Q1.061` `_250m_16_days_NDVI` y `_250m_16_days_pixel_reliability`, `geo` = GeoJSON de las celdas y `output: {"format": {"type": "netcdf4"}, "projection": "geographic"}`. Silver: descartar `pixel_reliability` > 1, media y desviación por celda y fecha.

Silver SMAP: el CSV trae una fila por punto y hora (8 por día); se agrupa por `cell_id` y fecha UTC con media y conteo.

### 2. POWER (DATA-005)

Una llamada por **celda POWER distinta**, no por celda de 9 km: con 20 celdas del piloto suelen ser 1-4 llamadas.

```python
import requests, numpy as np, pandas as pd
URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
P = "T2M_MAX,T2M_MIN,T2M,PRECTOTCORR,ALLSKY_SFC_SW_DWN,RH2M,WS2M,GWETROOT"

def power(lat, lon):
    r = requests.get(URL, timeout=180, params=dict(
        parameters=P, community="AG", latitude=lat, longitude=lon,
        start="19810101", end="20251231", format="JSON"))
    r.raise_for_status()
    df = pd.DataFrame(r.json()["properties"]["parameter"])
    df.index = pd.to_datetime(df.index, format="%Y%m%d")
    return df.replace(-999, np.nan)   # -999 = sin dato en POWER

cells["pkey"] = list(zip((cells.lat / .5).round(), (cells.lon / .625).round()))
# pedir una vez por pkey (con pausa entre llamadas), luego unir a cada cell_id
```

Renombrar a las columnas del contrato (`T2M_MAX` → `tmax_c`, etc.). La radiación antes de 1984 queda nula.

### 3. SoilGrids por WCS (DATA-007)

6 variables × 3 profundidades (0-5, 5-15, 15-30 cm) × 3 estadísticos (`mean`, `Q0.05`, `Q0.95`) = 54 recortes pequeños.

```python
from owslib.wcs import WebCoverageService
from pyproj import Transformer
IGH = "+proj=igh +lat_0=0 +lon_0=0 +datum=WGS84 +units=m +no_defs"
xmin, ymin = Transformer.from_crs(4326, IGH, always_xy=True).transform(LON_MIN, LAT_MIN)
xmax, ymax = Transformer.from_crs(4326, IGH, always_xy=True).transform(LON_MAX, LAT_MAX)

for var in ["clay", "sand", "silt", "soc", "phh2o", "bdod"]:
    wcs = WebCoverageService(f"http://maps.isric.org/mapserv?map=/map/{var}.map", version="2.0.1")
    for depth in ["0-5cm", "5-15cm", "15-30cm"]:
        for stat in ["mean", "Q0.05", "Q0.95"]:
            cov = f"{var}_{depth}_{stat}"
            resp = wcs.getCoverage(identifier=[cov], format="image/tiff",
                crs="http://www.opengis.net/def/crs/EPSG/0/152160",
                subsets=[("X", xmin, xmax), ("Y", ymin, ymax)])
            open(f"data/raw/soil/{cov}.tif", "wb").write(resp.read())
```

Silver: abrir con `rioxarray`, reproyectar a EPSG:6933, asignar cada píxel a su celda con `cell_of`, promediar y aplicar los factores de unidades. El bbox en Homolosine es aproximado; pidan un margen de 0.1°.

### 4. IMERG diario (DATA-006, opcional)

Son \~4,000 archivos para 2015-2025. Se leen en streaming por HTTPS y solo se baja la ventana del piloto; córranlo en segundo plano con varios hilos y, si no termina para H10, gold usa la lluvia de POWER.

```python
import earthaccess, xarray as xr
earthaccess.login()            # ~/.netrc o EARTHDATA_USERNAME / EARTHDATA_PASSWORD
res = earthaccess.search_data(short_name="GPM_3IMERGDF", version="07",
        temporal=("2015-01-01", "2025-12-31"),
        bounding_box=(LON_MIN, LAT_MIN, LON_MAX, LAT_MAX))

def one(f):
    ds = xr.open_dataset(f, engine="h5netcdf")
    # verificar orden de dimensiones: IMERG diario suele ser (time, lon, lat)
    return ds["precipitation"].sel(lat=slice(LAT_MIN, LAT_MAX),
                                   lon=slice(LON_MIN, LON_MAX)).load()

for f in earthaccess.open(res):   # paralelizar con ThreadPoolExecutor
    ...
```

### 5. Gold (DATA-009 con SCI-003)

ET0 por Hargreaves-Samani (FAO-56), con Ra = radiación extraterrestre calculada por latitud y día del año, en mm/día equivalentes:

```latex
ET_0 = 0.0023 \cdot R_a \cdot (T_{mean} + 17.8) \cdot \sqrt{T_{max} - T_{min}}
```

```python
def decade(d):  # 1..36
    return (d.month - 1) * 3 + np.minimum((d.day - 1) // 10, 2) + 1

daily["decade"] = decade(daily.date.dt)
daily["frost"] = daily.tmin_c < 0
daily["hot"] = daily.tmax_c > TH["hot_c"]           # thresholds.yaml
daily["heavy"] = daily.precip_mm > TH["heavy_mm"]
# percentil de humedad: rango del valor dentro de la misma celda y decena, 2015-2025
daily["smp"] = daily.groupby(["cell_id", "decade"]).sm_root_m3m3.rank(pct=True) * 100
```

Las funciones de indicadores las escribe SCI como funciones puras (SCI-003); DATA solo las ejecuta sobre silver y escribe gold.

## Calidad, manifest y pruebas de datos

Cada script termina escribiendo su entrada en `data/precomputed/manifest.json` y corriendo las comprobaciones de abajo; si una falla, el Parquet no se publica.

| Comprobación | Regla | Aplica a |
| --- | --- | --- |
| Esquema | Columnas y tipos iguales al contrato | Todos |
| Unicidad | Sin duplicados en la clave (`cell_id`, `date`) | Silver diario |
| Rangos | Tmin -30 a 45 °C, Tmax -20 a 55 °C, Tmax ≥ Tmin, lluvia 0-500 mm/día, humedad 0-0.7 m³/m³, NDVI -1 a 1, pH 3-10 | Silver |
| Relleno | Ningún `-999` / `-9999` sobrevive | Silver |
| Cobertura | % de días presentes por celda y año; < 90 % → `complete = false` | Silver y gold |
| Coherencia entre fuentes | Correlación mensual de lluvia IMERG vs POWER; humedad SMAP vs `GWETROOT` | Informe, no bloquea |
| Asignación espacial | Tres puntos conocidos caen en el `cell_id` esperado | Malla |

Entrada del manifest por fuente:

```json
{"source": "SPL4SMGP.008", "via": "AppEEARS task 1a2b...", "variables": ["sm_rootzone"],
 "period": ["2015-03-31", "2025-12-31"], "cells": 20, "downloaded_at": "2026-11-14T13:00Z",
 "resolution": "9 km EASE-2", "license": "NASA open data", "sha256": "...", "rows": 77880}
```

El endpoint `/v1/sources` y el panel de fuentes leen este archivo, así que cada cifra de la interfaz puede citar producto, versión y fecha de descarga.

## Cronograma de DATA y planes B

La única tarea que no depende del equipo es la cola de AppEEARS, por eso se lanza antes que todo lo demás; lo que no esté en silver a H10 entra por su plan B.

&#91;embedded content: plan de DATA · H0 a H10\]

POWER y SoilGrids corren mientras AppEEARS procesa; IMERG corre en segundo plano y es lo primero que se sacrifica.

| Si falla | Señal | Plan B | Qué se declara en la interfaz |
| --- | --- | --- | --- |
| AppEEARS SMAP | La tarea sigue en cola a H6 | `GWETROOT` de POWER como humedad de raíz | "Humedad de modelo, celda de \~55 km" |
| IMERG | No termina a H10 | `PRECTOTCORR` de POWER | Lluvia de POWER, \~55 km |
| AppEEARS NDVI (V1) | Sin respuesta a H24 | Se omite la capa y el suelo descubierto sale solo del calendario simulado | "Sin observación satelital de cobertura" |
| SoilGrids WCS | Error o servidor caído | Tabla de suelo regional fija, curada por SCI | "Suelo regional, no de la celda" |
| POWER API | Errores o límite de consultas | Leer el Zarr público `s3://nasa-power` | Ninguno: es la misma fuente |

## Fuentes

- [NASA POWER: metodología y resolución](https://power.larc.nasa.gov/docs/methodology/)
- [NASA POWER en el Registry of Open Data on AWS (`s3://nasa-power`)](https://registry.opendata.aws/nasa-power/)
- [NASA POWER: servicios en AWS](https://power.larc.nasa.gov/docs/services/aws/)
- [NSIDC: SMAP L4 SPL4SMGP](https://nsidc.org/data/spl4smgp)
- [Earthdata: SPL4SMGP.008 disponible en AppEEARS](https://www.earthdata.nasa.gov/data/alerts-outages/new-versions-smap-level-4-products-now-available-appeears)
- [GPM\_3IMERGDF V07 en el Registry of Open Data on AWS](https://registry.opendata.aws/nasa-gpm3imergdf/)
- [GES DISC: acceso S3 en región y credenciales temporales](https://data.gesdisc.earthdata.nasa.gov/s3credentialsREADME)
- [ISRIC: SoilGrids WCS](https://docs.isric.org/globaldata/soilgrids/wcs.html)
- [ISRIC: WCS desde Python](https://docs.isric.org/globaldata/soilgrids/WCS_from_Python.html)
- [ISRIC: estado de la API REST de SoilGrids](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_02.html)
- [Earthdata: transición de MODIS a VIIRS](https://www.earthdata.nasa.gov/data/alerts-outages/transition-from-modis-viirs)

* [Earthdata: Data Rods for Hydrology (GLDAS, NLDAS)](https://www.earthdata.nasa.gov/learn/articles/data-rods-for-hydrology)
* [FAO: GAEZ](https://www.fao.org/land-water/resources/tools/databases/gaez/en)
* [CoCoRaHS: países participantes](https://en.wikipedia.org/wiki/Community_Collaborative_Rain,_Hail_and_Snow_Network)
* Página oficial del reto, pestaña Resources (texto proporcionado por el equipo)
