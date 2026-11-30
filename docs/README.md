# docs — Documentos

**Estado actual:** `data_contract.md`, `data_quality.md`, `data_access.md`, `data_infra.md` y `app_data_map.md`.
`guia-de-la-app.md` describe la aplicación (hoy fuera de línea).

**Historia:** `plan_datos.md` y los documentos `00`-`05` son material de contexto y planeación; la tabla indica su
vigencia **al planear el proyecto**, no el estado final.

| Archivo | Qué es | Vigencia |
|---|---|---|
| `00_reto_oficial.md` | Texto oficial del reto (Background, Objectives, Considerations) | Vigente. Fuente de verdad de lo que pide el reto |
| `01_recursos_oficiales.md` | Lista oficial de datasets y recursos del reto | Vigente. 13 de 24 recursos solo cubren EE. UU. |
| `02_documento_maestro.md` | Plan del equipo: V0-V3, motor de recomendación, backlog, premios, riesgos, demo | Vigente en producto, motor, backlog y estrategia. **Desactualizado en datos y arquitectura** (ver abajo) |
| `03_integracion_fuentes_de_datos.md` | Análisis de fuentes: qué es cada una, acceso, formatos, malla de 9 km, esquemas silver/gold, recursos oficiales vs. México | Vigente en fuentes y esquemas. Piloto "noreste de México, 10-20 celdas" fue reemplazado por 4 zonas de Coahuila |
| `04_especificacion_etl.md` | Paso a paso de extracción (E1-E9), transformación (T1-T6), integración, indicadores gold, pruebas | Vigente en lógica. Las rutas `data/precomputed` y la ejecución en laptop son el plan B; el destino ahora es el lake en S3 |
| `05_arquitectura_aws_version_previa.md` | Arquitectura AWS con datos dentro de la imagen de la API | **Reemplazada** por la arquitectura vigente (Lambda ingesta → S3 → Glue → Athena → API). Sigue sirviendo para frontend (S3 + CloudFront), API en Lambda, CI/CD y seguridad |

## Cambios posteriores que estos documentos no reflejan

- Estado final: todo Coahuila (2,992 celdas, 5 regiones); SMAP y NDVI no se integraron (ver `data_contract.md`).

- Zonas: Sureste, La Laguna, Norte y Centro-Desierto de Coahuila (~140 celdas), con `zone_id` en todas las tablas.
- Datos: Glue (Python shell) + Glue Data Catalog + Athena con reutilización de resultados; sin DynamoDB; presupuesto 100 USD.
- Variables nuevas: SoilGrids `nitrogen` y `cec`; POWER `WS10M_MAX`; materia orgánica estimada (`soc × 1.724`).
- Entradas del agricultor nuevas: calidad del agua de riego y historial de granizo; tolerancia a salinidad en el catálogo.
- V1: "condiciones actuales" (POWER últimos 30 días + pronóstico Open-Meteo), CMS SOC Mexico (NASA, 90 m), GLDAS, GAEZ.
- Validación en el sur de Texas (CDL + NASS) es paso posterior, no MVP.
