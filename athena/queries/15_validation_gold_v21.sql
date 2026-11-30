-- Validación de gold v2.1 (columnas y vistas nuevas). Solo para DATA: usa tablas internas.
-- Reemplazar :new y :old (old = 2026111507). Esperado: n_diff = 0 en las columnas existentes.

-- 1) Regresión: las columnas que ya existían no cambian (todas las celdas: 1,077,120 / 107,712 / 29,920 filas).
SELECT count(*) AS n_rows,
       sum(CASE WHEN abs(n.tmax_mean - o.tmax_mean) > 1e-9 OR abs(n.precip_mm - o.precip_mm) > 1e-9
                  OR abs(n.et0_mm - o.et0_mm) > 1e-9 OR abs(n.smp_mean - o.smp_mean) > 1e-9
                  OR n.frost_days <> o.frost_days OR n.frost_days_m2 <> o.frost_days_m2
                  OR n.hot_days_38 <> o.hot_days_38 OR n.dry_spell_max_d <> o.dry_spell_max_d
                  OR n.ws_days <> o.ws_days OR n.windy_days <> o.windy_days OR n.complete <> o.complete
                THEN 1 ELSE 0 END) AS n_diff
FROM fieldshift_gold.indicators_decade n
JOIN fieldshift_gold.indicators_decade o
  ON o.cell_id = n.cell_id AND o.year = n.year AND o.decade = n.decade AND o.data_version = ':old'
WHERE n.data_version = ':new';

SELECT count(*) AS n_rows,
       sum(CASE WHEN abs(n.frost_prob - o.frost_prob) > 1e-9 OR abs(n.hot_prob_35 - o.hot_prob_35) > 1e-9
                  OR abs(n.precip_p50 - o.precip_p50) > 1e-9 OR n.vulnerable <> o.vulnerable
                  OR n.vulnerable_reasons <> o.vulnerable_reasons THEN 1 ELSE 0 END) AS n_diff
FROM fieldshift_gold.climatology_decade n
JOIN fieldshift_gold.climatology_decade o
  ON o.cell_id = n.cell_id AND o.decade = n.decade AND o.data_version = ':old'
WHERE n.data_version = ':new';

-- 2) Columnas nuevas coherentes: riesgo >= helada >= helada fuerte, y calor 38 >= 40.
SELECT count_if(frost_risk_days < frost_days) AS bad_frost, count_if(hot_days_40 > hot_days_38) AS bad_hot,
       count_if(frost_risk_days IS NULL OR hot_days_40 IS NULL) AS nulls
FROM fieldshift_gold.v_cell_indicators;

-- 3) v_cell_month: 12 filas por celda, coherente con v_cell_year (lluvia anual = suma de los 12 meses).
SELECT count(*) AS n_rows, count(DISTINCT cell_id) AS n_cells,
       count(*) - count(DISTINCT cell_id || '-' || cast(month AS varchar)) AS dup
FROM fieldshift_gold.v_cell_month;

SELECT max(abs(m.precip - y.precip)) AS max_abs_diff_mm, max(abs(m.et0 - y.et0)) AS et0_max_abs_diff_mm,
       max(abs(m.frost - y.frost)) AS frost_days_max_abs_diff
FROM (SELECT cell_id, sum(mean_precip_mm) AS precip, sum(mean_et0_mm) AS et0, sum(mean_frost_days) AS frost
      FROM fieldshift_gold.v_cell_month GROUP BY 1) m
JOIN (SELECT cell_id, avg(precip_mm) AS precip, avg(et0_mm) AS et0, avg(frost_days) AS frost
      FROM fieldshift_gold.v_cell_year GROUP BY 1) y ON y.cell_id = m.cell_id;

-- 4) v_cell_climate_summary: 1 fila por celda, invariantes y sentido físico por región.
SELECT count(*) AS n_rows, count(DISTINCT cell_id) AS n_cells,
       count_if(last_spring_frost_doy_p10 > last_spring_frost_doy_p50
                OR last_spring_frost_doy_p50 > last_spring_frost_doy_p90) AS bad_spring,
       count_if(wind_return_10y_kmh >= wind_return_25y_kmh OR wind_return_25y_kmh >= wind_return_50y_kmh) AS bad_wind,
       count_if(n_years <> 35) AS not_35_years
FROM fieldshift_gold.v_cell_climate_summary;

SELECT zone_id, count(*) AS n_cells,
       approx_percentile(last_spring_frost_doy_p50, 0.5) AS last_spring_p50_doy,
       approx_percentile(first_fall_frost_doy_p50, 0.5) AS first_fall_p50_doy,
       round(avg(share_years_without_frost), 2) AS share_no_frost,
       round(avg(annual_precip_mean_mm)) AS precip_mm, round(avg(precip_trend_mm_per_decade), 1) AS precip_trend,
       round(avg(annual_tmean_c), 1) AS tmean_c, round(avg(tmean_trend_c_per_decade), 2) AS tmean_trend,
       round(avg(wind_return_50y_kmh)) AS wind50_kmh
FROM fieldshift_gold.v_cell_climate_summary GROUP BY 1 ORDER BY 1;
