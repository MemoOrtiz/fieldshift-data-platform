# Mapa de datos de la app — campo del front → vista de gold → cálculo

> **Para:** BE y DATA. **Objetivo:** saber de dónde sale cada campo que pinta el front y detectar rápido
> qué se rompe si el front cambia sus tipos.
> **Base:** `nasa-farm-front/app/src/api/types.ts` en el commit `837b9fb` (14-nov-2026 23:48 UTC) y
> `docs/guia-de-la-app.md` §3, contrastado con el schema del backend `app/api/schemas/profile.py` (`main` en `afae356`).
> Datos: `data_version = 2026111508`, contrato `docs/data_contract.md` v2.1.
> Si `types.ts` cambia después de ese commit, revisar este mapa (en especial las filas ⚠️).

## Cómo leer las tablas

- **Vista / columnas:** de dónde lee BE (siempre `WHERE cell_id = ?`). "—" = no viene del lake.
- **Cálculo:** **gold** = ya viene calculado en la vista; **BE** = BE lo calcula en Python a partir de la vista.
- **Estado:**
  - ✅ **listo**: el dato existe y la unidad coincide.
  - 🔧 **BE calcula**: el insumo existe, falta el cálculo en la API.
  - ⚠️ **ojo**: existe, pero con otra unidad, umbral o forma que el front; BE debe convertir o decidir.
  - ⛔ **sin dato en el MVP**: no hay fuente en el lake; devolver `null` y un `gap`.
  - ➖ **no es de DATA**: lo resuelve BE, SCI o el agricultor.
- Las series diarias son de 1991-2025 (35 años, igual que la guía de la app); los indicadores precalculados de
  gold son de 2016-2025 (10 años). Para los resúmenes de clima del front, usar `v_cell_daily`.
- Unidades: el front pide viento en **km/h** (gold da m/s → × 3.6) y fechas como día del año.

## 1. Terreno del usuario (`Field`)

| Campo del front | Vista / columnas | Cálculo | Estado |
|---|---|---|---|
| `geometry` → celda | `v_cells.geometry_wkt`, `lat`, `lon` | BE: celda que contiene el centroide (o la dominante) | 🔧 |
| `centroid`, `area_ha` | — | BE, desde el polígono | ➖ |
| `admin.state`, `admin.municipality` | — | BE (geocodificación). `zone_id` **no** es municipio: es una región aproximada y hay celdas fuera de Coahuila | ➖ |
| `country` | — | BE. Ojo: el rectángulo incluye celdas de Texas | ➖ |
| Fuera de la malla | `v_cells` sin fila | BE: 404 `OUT_OF_REGION` | 🔧 |

## 2. Clima (`ClimateProfile`)

Desde gold v2.1 los bloques de clima salen **ya calculados** de `v_cell_month` (12 filas, 2016-2025) y
`v_cell_climate_summary` (1 fila, 1991-2025): BE ya no necesita leer `v_cell_daily` para el perfil. Los nombres del
schema de BE (`app/api/schemas/profile.py`) van entre paréntesis cuando difieren de los del front. Consulta lista:
`athena/queries/07_api_cell_climate.sql`.

| Campo del front (schema de BE) | Vista / columnas | Cálculo | Estado |
|---|---|---|---|
| `source_id` | `v_sources` (`nasa_power`) | — | ✅ |
| `years` | `v_cell_climate_summary.years_first`, `years_last` | gold | ✅ |
| `elevation_m` | `v_cells.cell_elev_m` | gold | ✅ |
| frost `threshold_c` | 0 °C (`config/thresholds.yaml`) | Gold usa Tmin < 0 °C; el front dice ≤ 0 °C (diferencia despreciable con datos continuos) | ✅ |
| frost `risk_threshold_c` (BE: `severe_threshold_c`) | +2 °C (front) / −2 °C (BE) | **El front y el schema de BE no piden lo mismo**: el front quiere riesgo ≤ +2 °C y BE helada fuerte < −2 °C. Gold entrega **las dos** | ✅ (BE decide cuál mostrar) |
| frost `last_spring_frost`, `first_fall_frost` (P10/P50/P90) | `v_cell_climate_summary.last_spring_frost_doy_p10/p50/p90`, `first_fall_frost_doy_p10/p50/p90` | gold, 35 años. BE convierte día del año a `MM-DD`. NULL si ningún año heló en esa temporada | ✅ |
| frost `frost_free_days`, `share_years_without_frost`, `years_analyzed` | `frost_free_days_p10/p50`, `share_years_without_frost`, `n_years` | gold | ✅ |
| frost `by_month[].prob_any_frost` | `v_cell_month.frost_prob` | gold | ✅ |
| frost `by_month[].mean_frost_days`, `record_tmin_c` | `mean_frost_days`, `record_tmin_c` | gold | ✅ |
| frost `by_month[].mean_frost_risk_days` (BE: `mean_severe_frost_days`) | `mean_frost_risk_days` (≤ +2 °C) y `mean_severe_frost_days` (< −2 °C) | gold, las dos | ✅ |
| rain `annual_mean_mm`, `annual_p20_mm`, `annual_p80_mm`, `annual_cv`, `trend_mm_per_decade` | `v_cell_climate_summary.annual_precip_mean_mm`, `_p20_mm`, `_p80_mm`, `annual_precip_cv`, `precip_trend_mm_per_decade` | gold, 35 años | ✅ |
| rain `rainy_months` | `rainy_months` (texto `"6,7,8,9"`) | BE parte el texto en lista | ✅ |
| rain `wet_day_p95_mm`, `days_per_year_over_25mm/50mm` | mismas columnas | gold | ✅ |
| rain `by_month[]` (`mean_mm`, `p20_mm`, `p80_mm`, `mean_heavy_rain_days`) | `v_cell_month.mean_precip_mm`, `p20_precip_mm`, `p80_precip_mm`, `mean_heavy_rain_days` | gold | ✅ |
| heat `by_month[].mean_tmax_c/mean_tmin_c/record_tmax_c/mean_gdd_base10` | mismas columnas en `v_cell_month` | gold | ✅ |
| heat `mean_days_over_30c/35c/40c` (BE: `30c/35c/38c`) | `mean_days_over_30c`, `_35c`, `_38c`, `_40c` | gold, las cuatro | ✅ |
| heat `annual_mean_c`, `trend_c_per_decade`, `hottest_month`, `annual_gdd_base10` | `annual_tmean_c`, `tmean_trend_c_per_decade`, `hottest_month`, `annual_gdd_base10` | gold | ✅ |
| wind `annual_max_mean_kmh`, `record_kmh`, `windiest_month` | `annual_max_wind_mean_kmh`, `record_wind_kmh`, `windiest_month` | gold, ya en km/h | ✅ |
| wind `by_month[]` (`mean_daily_max_kmh`, `record_kmh`) | `v_cell_month.mean_daily_max_wind_kmh`, `record_wind_kmh` | gold, km/h | ✅ |
| wind `return_levels_kmh[].sustained_kmh` | `wind_return_10y_kmh`, `_25y_kmh`, `_50y_kmh` | gold (Gumbel, método de momentos) | ✅ |
| wind `estimated_gust_kmh`, `gust_factor_assumed` | — | BE: sostenido × 1.4 (supuesto del front) | 🔧 una línea |
| light `by_month[]`, `annual_mean_dli_mol_m2_day` | `v_cell_month.mean_solar_mj_m2_day`, `mean_dli_mol_m2_day`; `v_cell_climate_summary.annual_mean_dli_mol_m2_day` | gold | ✅ |
| **risk_calendar** | `v_cell_profile` (36 decenas) | El schema de BE ya adoptó **decenas** (`RiskDecade`), no las 52 semanas del front: `p_frost` = `frost_prob`, `p_frost_severe` = `frost_m2_prob`, `p_heat_35c` = `hot_prob_35`, `p_heavy_rain` = `heavy_rain_prob`, `p_water_stress` = `ws_prob`, `precip_p50_mm` = `precip_p50`, `et0_p50_mm` = `et0_p50`, `vulnerable`, `vulnerable_reasons` (texto con comas → lista) | ✅ (decenas) |
| risk_calendar `p_frost_risk` (solo front) | `v_cell_profile.frost_risk_prob` | gold | ✅ |
| risk_calendar `p_hail_proxy` | `v_cell_daily` + `v_cells.cell_elev_m` | BE: proxy de evidencia baja | 🔧 |

## 3. Suelo (`SoilProfile`)

`v_cell_soil` da 3 capas (`0-5`, `5-15`, `15-30`); el front acepta `layers[]` con `depth_cm: [inicio, fin]`
(usar `depth_top_cm`, `depth_bottom_cm`).

| Campo del front | Vista / columnas | Cálculo | Estado |
|---|---|---|---|
| `source_id` | `v_sources` (`soilgrids`) | — | ✅ |
| `layers[].soc_g_kg`, `ph`, `cec_cmol_kg`, `clay_pct`, `sand_pct`, `silt_pct`, `awc_mm_per_m` | mismas columnas | gold | ✅ |
| `layers[].om_pct` | `om_pct_est` | gold (estimación: carbono × 1.724 ÷ 10) | ✅ (otro nombre) |
| `layers[].n_total_g_kg` | `nitrogen_g_kg` | gold | ✅ (otro nombre) |
| `layers[].bulk_density_g_cm3` | `bdod_kg_dm3` | gold; kg/dm³ = g/cm³, mismo número | ✅ (otro nombre) |
| `texture_class` (uno solo) | `v_cell_soil.texture_class` (uno por capa) | BE elige: capa `0-5` o la más frecuente | ⚠️ |
| `k_factor` (uno solo) | `k_factor` de la capa `0-5` | gold | ✅ |
| `confidence` | `low_coverage`, `valid_pixel_pct`, `_p05`/`_p95` | BE: bajar a `low` si `low_coverage` o si `awc_mm_per_m` < 30 (ver `data_quality.md` §8.3) | 🔧 |
| `lab` | — | Lo captura el agricultor | ➖ |
| Fósforo, potasio, micronutrientes | — | Sin fuente global | ⛔ |

## 4. Terreno (`TerrainProfile`)

| Campo del front | Vista / columnas | Cálculo | Estado |
|---|---|---|---|
| `source_id` | `v_sources` (`copernicus_dem_glo90`; la guía dice SRTM 30 m) | — | ⚠️ corregir la etiqueta en el front |
| `elevation_m.mean/min/max` | `v_cell_terrain.elev_mean_m`, `elev_min_m`, `elev_max_m` | gold | ✅ |
| `slope_pct.mean/p90` | `slope_mean_pct`, `slope_p90_pct` | gold | ✅ |
| `aspect_dominant` (string, no nulo) | `aspect_dominant` | Gold usa `N, NE, E, SE, S, SO, O, NO` y **NULL si la celda es plana** | ⚠️ BE mapea NULL a un texto ("plano") |
| `cold_air_pooling_share` | igual | gold (estimación) | ✅ |

## 5. Agua (`WaterProfile`)

| Campo del front | Vista / columnas | Cálculo | Estado |
|---|---|---|---|
| `et.by_month[].et0_mm` | `v_cell_month.mean_et0_mm` | gold | ✅ |
| `et.by_month[].et_mm` (ET real, MODIS MOD16) | — | Sin fuente | ⛔ |
| `water_balance_by_month[].p_minus_et0_mm` | `v_cell_month.mean_p_minus_et0_mm` | gold | ✅ |
| `soil_moisture.by_month[].mean_m3_m3` | `v_cell_daily.gwetroot_frac` | **No es m³/m³**: es fracción de saturación 0-1 de un modelo (POWER, ~55 km). SMAP no se integra | ⚠️ BE cambia la etiqueta o devuelve `null` + `gap` |
| `groundwater` (GRACE) | — | Sin fuente | ⛔ |

## 6. Vegetación, uso de suelo y peligros

| Campo del front | Vista / columnas | Cálculo | Estado |
|---|---|---|---|
| `vegetation.ndvi_by_month`, `vigor_trend_per_decade` | `ndvi_mean`, `bare_prob` (vacías) | NDVI fuera del MVP (decisión C1) | ⛔ |
| `vegetation.bare_soil_months` | — | Front/BE: meses que no cubre la rotación declarada | ➖ |
| `land_use` (CDL) | — | Solo EE. UU.; no cubre México | ⛔ |
| `hazards.hail` | `v_cell_daily` + elevación | BE: proxy de evidencia baja | 🔧 |

## 7. Fuentes y vacíos (`sources`, `gaps`)

| Campo del front | Vista / columnas | Cálculo | Estado |
|---|---|---|---|
| `sources[].id/dataset/provider/resolution/period/url` | `v_sources.source_id`, `name`, `organization`, `resolution`, `period`, `url` | BE mapea nombres; mostrar solo `status = 'in_use'` | ✅ |
| `gaps[]` | `v_sources.status = 'not_used'` + `data_contract.md` §4 | BE arma los mensajes | 🔧 |

## 8. Otras pantallas

| Bloque del front | Insumo en gold | Estado |
|---|---|---|
| `GreenhouseReport.wind` | `v_cell_climate_summary.wind_return_10y/25y/50y_kmh` (BE interpola la resistencia declarada) | ✅ |
| `GreenhouseReport.light` | `v_cell_month.mean_dli_mol_m2_day` (BE aplica la transmisión de la cubierta) | ✅ |
| `GreenhouseReport.temperature.heating_degree_hours_base12` | `v_cell_daily.tmin_adj_c` | 🔧 |
| `GreenhouseReport.temperature.hours_over_35c_outside` | Solo hay datos **diarios**: BE estima horas con un supuesto | ⚠️ |
| `GreenhouseReport.co2` (OCO-2) | No está en el lake | ⛔ (valor de referencia fijo) |
| `FutureClimate` (CMIP6) | No está en el lake (Open-Meteo / NEX-GDDP) | ➖ |
| Motores de aptitud y rotación (`SuitabilityDetail`, `Strategy`) | Insumos: `v_cell_daily`, `v_cell_indicators`, `v_cell_profile`, `v_cell_soil`, `v_cell_terrain` | ➖ (BE + SCI) |
| `Crop` (catálogo), calidad del agua, granizo declarado | — | ➖ (SCI / agricultor) |

## 9. Resumen de los ⚠️ (estado tras gold v2.1)

| # | Desajuste | Estado |
|---|---|---|
| 1 | Riesgo de helada ≤ +2 °C (front) vs helada fuerte < −2 °C (BE) | ✅ Gold entrega las dos (`frost_risk_*` y `*_severe_*` / `frost_m2_prob`); BE elige qué mostrar |
| 2 | Calor > 40 °C (front) vs > 38 °C (BE) | ✅ Gold entrega 30/35/38/40 |
| 3 | Calendario por semana (front) vs decenas (BE) | ✅ BE ya adoptó decenas; `v_cell_profile` lo sirve |
| 4 | Humedad del suelo en m³/m³ | ⚠️ Los datos mandan: es fracción de saturación de modelo (POWER). BE cambia la etiqueta o devuelve `null` + `gap` |
| 5 | Textura y orientación únicas o no nulas | ✅ El schema de BE ya admite nulos; textura = capa `0-5` |
| 6 | Etiqueta de terreno "SRTM 30 m" | ⚠️ Texto del front y del fixture de BE (`"srtm"`): el dato es `copernicus_dem_glo90` |
| 7 | Viento en km/h | ✅ Las vistas nuevas ya lo dan en km/h |
