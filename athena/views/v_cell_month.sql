-- 12 filas por celda (meses): climatología mensual 2016-2025 lista para los bloques by_month de la API.
-- Probabilidad = fracción de años con al menos un evento en el mes (sobre la serie diaria). Temperaturas ajustadas por altura.
-- Filtra la data_version vigente por dentro; gold_build la recrea al publicar ({data_version} se sustituye).
CREATE OR REPLACE VIEW fieldshift_gold.v_cell_month AS
SELECT
  cell_id,
  zone_id,
  month,
  n_years,
  frost_prob,
  frost_risk_prob,
  frost_severe_prob,
  mean_frost_days,
  mean_frost_risk_days,
  mean_severe_frost_days,
  record_tmin_c,
  mean_tmax_c,
  mean_tmin_c,
  record_tmax_c,
  mean_gdd_base10,
  mean_days_over_30c,
  mean_days_over_35c,
  mean_days_over_38c,
  mean_days_over_40c,
  mean_precip_mm,
  p20_precip_mm,
  p80_precip_mm,
  mean_heavy_rain_days,
  mean_daily_max_wind_kmh,
  record_wind_kmh,
  mean_solar_mj_m2_day,
  mean_dli_mol_m2_day,
  mean_et0_mm,
  mean_p_minus_et0_mm
FROM fieldshift_gold.climate_month
WHERE data_version = '{data_version}'
