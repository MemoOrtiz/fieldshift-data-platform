-- API: bloques de clima del perfil (GET /fields/{id}/profile) ya calculados en gold (v2.1).
-- Con estas dos consultas BE arma frost, rain, heat, wind y light sin leer v_cell_daily.

-- 1) by_month (12 filas, ventana 2016-2025). Mapeo al schema de BE (app/api/schemas/profile.py):
--    FrostMonth.prob_any_frost = frost_prob; mean_frost_days; mean_severe_frost_days (< -2 °C); record_tmin_c
--    RainMonth.mean_mm = mean_precip_mm; p20_mm = p20_precip_mm; p80_mm = p80_precip_mm; mean_heavy_rain_days
--    HeatMonth: mean_tmax_c, mean_tmin_c, record_tmax_c, mean_gdd_base10, mean_days_over_30c/35c/38c (40c: front)
--    WindMonth.mean_daily_max_kmh = mean_daily_max_wind_kmh; record_kmh = record_wind_kmh
--    LightMonth: mean_solar_mj_m2_day, mean_dli_mol_m2_day
--    Water: et0_mm = mean_et0_mm; p_minus_et0_mm = mean_p_minus_et0_mm
--    Front (types.ts): mean_frost_risk_days / frost_risk_prob (<= +2 °C) y mean_days_over_40c.
SELECT month, n_years, frost_prob, frost_risk_prob, frost_severe_prob, mean_frost_days, mean_frost_risk_days,
       mean_severe_frost_days, record_tmin_c, mean_tmax_c, mean_tmin_c, record_tmax_c, mean_gdd_base10,
       mean_days_over_30c, mean_days_over_35c, mean_days_over_38c, mean_days_over_40c,
       mean_precip_mm, p20_precip_mm, p80_precip_mm, mean_heavy_rain_days,
       mean_daily_max_wind_kmh, record_wind_kmh, mean_solar_mj_m2_day, mean_dli_mol_m2_day,
       mean_et0_mm, mean_p_minus_et0_mm
FROM fieldshift_gold.v_cell_month
WHERE cell_id = ?
ORDER BY month;

-- 2) Resúmenes de serie larga (1 fila, 1991-2025). Fechas como día del año (doy); BE las pasa a MM-DD.
--    Frost.last_spring_frost.p10/p50/p90 = last_spring_frost_doy_p10/p50/p90 (NULL si ningún año heló antes del 1-jul)
--    Frost.frost_free_days.p10/p50; share_years_without_frost
--    Rain.annual_mean_mm = annual_precip_mean_mm; annual_p20/p80; annual_cv; trend_mm_per_decade;
--         rainy_months = texto "6,7,8,9" (vacío = ninguno)
--    Heat.annual_mean_c = annual_tmean_c; trend_c_per_decade = tmean_trend_c_per_decade; hottest_month
--    Wind.return_levels_kmh: sustained_kmh = wind_return_10y/25y/50y_kmh; la ráfaga (x 1.4) la aplica BE
--    Light.annual_mean_dli_mol_m2_day
SELECT *
FROM fieldshift_gold.v_cell_climate_summary
WHERE cell_id = ?;
