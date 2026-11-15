# Documento maestro del equipo (texto)

> Exportado como texto plano; las tablas aparecen como una celda por línea. Plan V0-V3, backlog, premios y riesgos.

Field Shift — Documento maestro NASA Space Apps 2026
Nov 11, 2026 · @Someone
1. Resumen ejecutivo y verificación del reto
Propuesta: RotaSat (nombre provisional) es una herramienta web de apoyo a decisiones que, para un terreno dibujado en el mapa, convierte 10+ años de datos NASA (lluvia, temperatura, humedad del suelo, vegetación) en un perfil de vulnerabilidad agroclimática y compara tres rotaciones (la actual y dos alternativas) con puntajes explicables, incertidumbre visible y las prioridades del agricultor como pesos ajustables.
Decisión central de diseño: el producto es un motor de reglas agronómicas + scoring multicriterio transparente, no machine learning ni IA generativa. Razón: no hay datos de rendimiento para entrenar, los jueces científicos valoran validez y explicabilidad, y un agrónomo puede auditar reglas, no pesos de una red neuronal.
Hechos verificados vs. lo que no pude verificar
Tema
Estado
Detalle
Fechas del hackathon
Verificado
14-15 nov 2026; el envío abre el 14 nov a las 9:00 hora local (Internshala, FAQ oficial)
Juicio
Verificado
Comienza el 16 nov (NASA SMD)
Tamaño de equipo
Verificado
Máximo 6 participantes; todos deben estar registrados en el mismo Local Event para ser elegibles a premios (guía de envío)
Demo obligatoria
Verificado
Todo equipo debe entregar un Project Demo (guía de envío 2025)
Criterios de juicio
Verificado para 2025, 2026 por confirmar
Impact, Creativity, Validity, Relevance, Presentation (guía 2025). Las guías 2026 se publican el 13 nov: revisarlas ese día
Elegibilidad global
Verificado
Debe responder a un reto oficial (Judging & Awards Guide)
Texto del reto "Field Shift"
No verificado
La página oficial bloquea la lectura automatizada; el alcance de este documento sale del prompt que me diste. Léela completa antes del sábado
Definición de Best Use of Storytelling
No verificado
Existe como premio (ganó HerCode Space en 2025), pero no obtuve su definición textual
Premios: lo que dice la definición oficial (2025)
Premio
Definición
Fuente
Best Use of Science
El proyecto que hace el mejor y más válido uso de la ciencia o del método científico
Awards 2025
Best Use of Data
El que hace accesibles los datos espaciales o los aprovecha para una aplicación única
Awards 2025
Local Impact
El que demuestra el mayor potencial de impacto local
Awards 2025
Galactic Impact
El de mayor potencial para mejorar la vida en la Tierra o en el universo
Judging Guide
Best Use of Technology
El uso más innovador de tecnología
Awards 2025
Los premios son nominaciones de un comité de expertos; ninguna funcionalidad garantiza ganar.
Contexto competitivo relevante
• Ya existen herramientas NASA-adyacentes como NASA Acres (consorcio de agricultura de EE. UU.) y plataformas como FutureFarmNow (satélite + suelo + clima para California, con asistente bilingüe). El mapa agroclimático con datos satelitales no es novedoso por sí solo.
• Un dato de campo a tener presente: en una encuesta citada por RFD-TV, solo 6 % de agricultores confiaba en la IA como fuente de decisión, frente a 56 % en agrónomos técnicos. Refuerza la apuesta por explicabilidad sobre "magia" de IA.
2. Fuentes de datos
La combinación mínima recomendada son seis fuentes: NASA POWER, GPM IMERG, SMAP L4, MODIS NDVI, SoilGrids y FAO (EcoCrop + FAO-56), más SRTM si el equipo tiene capacidad. Cada una cambia una decisión concreta; el resto se reserva para V2 o V3.
Aviso de verificación: las resoluciones y latencias de la tabla vienen de mi conocimiento de los catálogos, y solo SMAP está confirmado contra la página de productos que adjuntaste. Antes de fijar contratos, el responsable de datos debe confirmar cada fila contra su catálogo oficial (tarea DATA-001).
Tabla comparativa
Fuente (organización)
Variables útiles
Resolución aprox.
Acceso
Qué decisión cambia
Fase
NASA POWER (NASA LaRC)
T2M, T2M_MAX/MIN, PRECTOTCORR, radiación, RH2M, viento, GWETROOT (humedad de raíz)
Gruesa (≈ 0.5° meteorología), diaria, desde 1981
REST API sin llave, JSON/CSV
Estrés térmico, días calurosos, ET de referencia, ventana de siembra. Plan B de humedad si SMAP falla
V0
GPM IMERG (NASA GSFC)
Precipitación
≈ 10 km, 30 min, desde 2000
GES DISC vía earthaccess (cuenta Earthdata)
Variabilidad de lluvia, rachas secas, eventos intensos (riesgo de erosión)
V0 (precalculado)
SMAP L4_SM (NASA JPL/GSFC; NSIDC)
Humedad de superficie (0-5 cm) y de zona radicular (0-1 m)
9 km, cada 3 h, desde 2015; latencia hasta 7 d (según la página de SMAP)
NSIDC DAAC vía earthaccess, HDF5
Disponibilidad de agua para raíces, estrés hídrico
V0 (precalculado)
MODIS NDVI/EVI (MOD13) (NASA, LP DAAC)
NDVI
250 m, cada 16 d, desde 2000
AppEEARS (API por polígono)
Períodos de suelo descubierto, fenología observada, validación de calendarios
V0-V1
SoilGrids (ISRIC)
Arcilla, arena, limo, carbono orgánico, pH, densidad aparente, con cuantiles de incertidumbre
250 m, 6 profundidades
REST API (con límites) o WCS; precalcular
Textura → capacidad de retención; reglas de pH y carbono
V0
FAO: EcoCrop + FAO-56 (Kc)
Rangos de temperatura, lluvia, pH, ciclo; coeficientes de cultivo
Tabular
Descarga / curaduría manual
Compatibilidad de cultivos y demanda hídrica
V0 (catálogo curado)
SRTM (NASA/NGA, LP DAAC)
Elevación, pendiente
≈ 30 m
AppEEARS / OpenTopography
Riesgo de erosión (pendiente)
V1
HLS (Landsat + Sentinel-2)
NDVI de alta resolución
30 m, días
CMR-STAC + earthaccess; pesado
Cobertura a nivel de parcela
V2
ECOSTRESS
Evapotranspiración, estrés hídrico
≈ 70 m, revisita irregular
LP DAAC / AppEEARS
Estrés hídrico fino; cobertura temporal dispersa
V3
GRACE / GRACE-FO
Anomalía de agua terrestre
≈ 300 km, mensual
PO.DAAC
Solo contexto regional de sequía/acuífero; no para parcela
V3
GEDI
Altura de dosel (líder)
Huellas de 25 m
LP DAAC
Casi irrelevante para cultivos anuales
Descartada
Fuentes no NASA para el piloto en México
Fuente
Uso
Nota
SIAP (Servicio de Información Agroalimentaria y Pesquera)
Estadísticas de cultivos por municipio: qué se siembra y cuándo
Para contextualizar la demo, no para validar rendimientos de una parcela
SMN/CONAGUA
Estaciones meteorológicas
Verificar que POWER/IMERG se parezcan a una estación real (validación cruzada)
INEGI (edafología)
Cartas de suelo nacionales
Comparación cualitativa con SoilGrids
USDA CDL
Capa de cultivos
Solo EE. UU.; no aplica a México
Las licencias de los datos NASA son abiertas; SoilGrids usa CC BY 4.0 (atribución obligatoria). Confirmar las demás en cada catálogo y reunir todas las atribuciones en un solo archivo DATA_SOURCES.md.
Cómo tratar resoluciones distintas sin engañar
1. La unidad de análisis es la "zona agroclimática" (≈ 9 km), no la parcela. Cada tarjeta dice qué tamaño de celda respalda el dato ("SMAP: celda de 9 km que contiene tu terreno").
2. Mostrar la huella de la celda sobre el mapa, junto al polígono del agricultor.
3. Usar anomalías y percentiles históricos (p. ej. "un año en el percentil 10 de humedad") en vez de valores absolutos de campo, que el satélite no puede garantizar.
4. Fusión por tipo de dato: variables continuas gruesas (clima, humedad) → valor de la celda; variables finas (NDVI, suelo) → media ponderada por área dentro del polígono, con desviación estándar como medida de heterogeneidad.
5. Etiqueta de confianza espacial (alta/media/baja) según cuántos datos finos hay y qué tan heterogéneo es el polígono.
6. Texto prohibido en la interfaz: "tu parcela tiene X % de humedad". Texto permitido: "en tu zona (celda de 9 km) la humedad de raíz estuvo bajo el umbral N días por año".
El valor incremental de cada fuente se resume así: POWER da temperatura y radiación, IMERG afina la lluvia, SMAP aporta el agua en el suelo que ninguna de las dos mide, MODIS permite comprobar con observaciones lo que el modelo supone, y SoilGrids con FAO cierran la compatibilidad suelo-cultivo.
3. Modelo científico y motor de recomendación
Arquitectura algorítmica elegida: un enfoque híbrido y determinista en cuatro pasos: (1) reglas duras que descartan cultivos y secuencias inválidas, (2) enumeración de rotaciones válidas, (3) scoring multicriterio con pesos del agricultor y (4) repetición histórica de cada rotación contra el clima real de cada año para obtener rangos de incertidumbre. No usamos machine learning porque no hay datos de rendimiento para entrenarlo ni para validarlo.
Comparación de alternativas
Enfoque
A favor
En contra
Decisión
Motor de reglas agronómicas
Auditable por un agrónomo; no necesita datos de rendimiento
Reglas deben ser curadas a mano
Usar (restricciones duras)
Scoring multicriterio (MCDA)
Transparente; admite prioridades del agricultor
Pesos son subjetivos
Usar (núcleo)
Optimización bajo restricciones (ILP)
Óptimo garantizado
Sobreingeniería: el espacio es de unos miles de combinaciones
No: fuerza bruta basta
Modelos estadísticos (regresión clima-rendimiento)
Científicamente común
Requiere rendimientos locales que no tenemos
No ahora; V3 si hay datos
Machine learning
Capta no linealidades
Caja negra, sin datos de entrenamiento, difícil de defender
No
IA generativa
Buena para redactar
Puede inventar agronomía
Solo opcional en V3 para parafrasear explicaciones ya calculadas
Qué es medición, qué es derivado y qué es inferido
La interfaz etiqueta cada cifra con una de estas cuatro clases y un color distinto.
Clase
Ejemplos
Cómo se muestra
Observación satelital o de modelo NASA
Lluvia IMERG, NDVI MODIS, humedad SMAP L4 (producto asimilado, no medición directa de 1 m)
Con fuente, resolución y periodo
Indicador derivado
Días con Tmax > umbral, rachas secas, días de suelo descubierto
Con fórmula visible
Estimación
Humedad relativa de raíz, ET0 por Hargreaves
Con rango P10-P90
Recomendación inferida
Puntaje de una rotación
Con desglose y supuestos
Indicadores calculables con los datos (por año y por temporada)
Indicador
Definición
Unidad
Fuente
Días de calor crítico (HD)
N.º de días de la etapa sensible con Tmax > T_cr del cultivo
d
POWER
Balance P − ET0
Lluvia de la temporada menos ET0 de referencia (Hargreaves-Samani con Tmax, Tmin y radiación extraterrestre)
mm
IMERG/POWER
Racha seca máxima (DS)
Días consecutivos con lluvia < 1 mm dentro de la temporada
d
IMERG
Percentil de humedad de raíz (SMP)
Posición del valor diario dentro de la climatología local de SMAP L4 (2015-hoy)
0-100
SMAP L4
Fracción de estrés hídrico (WS)
Proporción de días de la temporada con SMP < 20 (umbral de diseño, ajustable)
0-1
SMAP L4
Suelo descubierto (BS)
Proporción del año con NDVI < 0.25 observado, o días sin cultivo/cobertura simulados en la rotación
0-1
MODIS / calendario
Eventos de lluvia intensa (EL)
Días con precipitación > 25 mm
d
IMERG
Índice relativo de erosión (ER)
EL × BS × factor de pendiente; inspirado en RUSLE, no es RUSLE ni estima toneladas
índice 0-1
IMERG, MODIS, SRTM
Umbrales como 20 % de percentil, NDVI 0.25 o 25 mm son parámetros de diseño, no hechos científicos; se exponen en un archivo de configuración y se someten al análisis de sensibilidad. Usar el percentil local en lugar de umbrales absolutos evita depender de los parámetros de suelo internos de SMAP L4.
Detección de periodos vulnerables
Se calcula, para cada decena del año, la frecuencia histórica de (a) estrés hídrico, (b) calor crítico y (c) suelo descubierto con lluvia intensa. Una decena es "vulnerable" si alguna frecuencia supera su percentil 75 respecto al propio terreno. Resultado: un calendario de calor con tres capas.
Compatibilidad de cultivos y generación de rotaciones
Restricciones duras (eliminan): temperatura letal o helada en la etapa sensible, ciclo más largo que la ventana disponible, pH o textura fuera del rango de FAO EcoCrop, secuencia en la misma familia botánica sin intervalo mínimo, repetición del mismo cultivo antes del intervalo configurado.
Enumeración: con un catálogo curado de 10-14 cultivos y prácticas (p. ej. maíz, sorgo, frijol, cebada, avena, cultivo de cobertura leguminoso, barbecho) y ciclos de 3 temporadas hay del orden de 1 000-3 000 secuencias; se enumeran todas, se filtran y se conservan las mejores de cada "estilo" (la mejor por puntaje, la más protectora del suelo, la de menor consumo de agua) para evitar tres variantes casi iguales.
Beneficios de leguminosas y coberturas: se codifican como etiquetas cualitativas con referencia bibliográfica (+1 / 0 / −1), nunca como porcentajes de mejora. Ejemplo: "leguminosa: potencial de aporte de nitrógeno; magnitud depende de manejo". La interfaz lo dice así.
Scoring multicriterio
Cada rotación r y cada año histórico y recibe subíndices s_k en [0, 1] (1 = mejor), con normalización contra rangos de referencia fijos, no contra el mínimo y máximo del conjunto, para que los puntajes no cambien al agregar candidatos:
s_k(r,y) = \mathrm{clip}\left(1 - \frac{x_k(r,y) - x_k^{\min}}{x_k^{\max} - x_k^{\min}},\; 0,\; 1\right)
S(r,y) = \sum_{k} w_k \, s_k(r,y), \qquad \sum_k w_k = 1,\; w_k \ge 0
Criterios k: estrés hídrico, calor, demanda de agua, suelo descubierto, erosión, proxy de salud del suelo (leguminosa, diversidad, raíces) y viabilidad económica declarada por el agricultor (escala 1-5; no la estimamos). Los pesos w_k salen de los controles de prioridad. Los cultivos con restricción obligatoria del agricultor (por ejemplo "no tengo riego" o "no siembro soya") se aplican como filtros, no como pesos.
Salida por rotación: puntaje mediano sobre los años, rango P10-P90 y estabilidad de la comparación ("B supera a A en 8 de 11 años").
Pseudocódigo
def recomendar(field, prefs, catalog, climate):
    ctx = build_context(field, climate)            # indicadores por año y decena
    crops = [c for c in catalog if hard_ok(c, ctx, prefs)]   # reglas duras
    seqs = [s for s in product(crops, repeat=prefs.cycle_len) if seq_ok(s)]
    scored = []
    for s in seqs:
        per_year = [score(s, ctx.year(y), prefs.weights) for y in ctx.years]
        scored.append(Result(s, median(per_year), p10_p90(per_year),
                             breakdown(s, ctx, prefs.weights)))
    picks = diverse_top(scored, styles=["best", "soil", "water"], k=2)
    baseline = evaluate(prefs.current_rotation, ctx, prefs.weights)
    return compare([baseline] + picks, sensitivity=weight_perturbation(prefs.weights, n=200))
Ejemplo de entrada y salida (valores ilustrativos, no verificados)
Entrada: polígono de ~12 ha en el noreste de México; rotación actual = maíz → maíz → sorgo; prioridades: agua 0.35, suelo 0.30, calor 0.15, erosión 0.10, economía 0.10.
Salida: A (actual) mediana 0.48, P10-P90 0.31-0.62; B (con leguminosa y cobertura) 0.61, 0.47-0.70; C (sorgo + avena) 0.57, 0.44-0.69; B supera a A en 9 de 11 años. Estas cifras son un ejemplo de formato y no un resultado del sistema.
Análisis de sensibilidad
1. Pesos: 200 muestras Dirichlet centradas en los pesos del usuario; se reporta el porcentaje de muestras en que cada rotación queda primera.
2. Umbrales: variar ±20 % cada umbral de diseño; si el orden cambia, la interfaz lo marca como "clasificación sensible".
3. Datos faltantes: si una fuente falla, el criterio asociado se desactiva, los pesos se renormalizan y se muestra un aviso.
Validación sin datos de rendimiento
Prueba
Qué demuestra
Qué no demuestra
Reproducir años secos documentados (p. ej. el de sequía severa en el norte de México en 2011; verificar el año con SMN)
El indicador de estrés detecta eventos reales
Impacto en rendimientos
Correlación SMAP vs NDVI MODIS (misma zona y temporada)
La humedad modelada se relaciona con la respuesta de la vegetación
Causalidad por cultivo
POWER/IMERG vs estación SMN cercana
Calidad de clima
Representatividad de la parcela
Calendario simulado vs fenología NDVI observada
Las ventanas de siembra son plausibles
Calendario real de un agricultor
Revisión de la tabla de reglas por un agrónomo
Validez agronómica de reglas
Resultados cuantitativos
Limitaciones científicas que debemos declarar
• Los datos son zonales (≈ 9 km); no se mide la parcela.
• SMAP L4 es un producto de modelo asimilado, no una medición directa de la raíz.
• No modelamos rendimiento, plagas ni enfermedades: solo aplicamos reglas de secuencia.
• Las etiquetas de beneficios son cualitativas y dependen del manejo.
• Los puntajes comparan alternativas; no son un pronóstico ni prueban mejoras reales.
• El clima pasado no garantiza el futuro; no se usan proyecciones climáticas en V0-V1.
4. Alcances incrementales: V0, V1, V2, V3
Capacidad real: seis personas × 48 h calendario × ~55 % de horas efectivas (descanso, revisiones, bloqueos) ≈ 160 horas-persona. V0 + V1 suman ~110 h, lo que deja ~50 h de margen para integración, errores, video y documentación. V2 solo se intenta con V1 estable; V3 es aspiracional y no cabe.
Regla incremental: V0 define el contrato de datos y la arquitectura final (archivos precalculados + API + motor Python). V1, V2 y V3 solo agregan fuentes, indicadores y pantallas sobre esos mismos contratos.
Pregunta pendiente de verificar: si las reglas locales permiten adelantar trabajo antes del 14 nov (por ejemplo, descargar y precalcular datos públicos). Confirmarlo con el Local Lead hoy; el plan asume que solo la preparación no-código (investigación, cuentas Earthdata, curaduría del catálogo de cultivos) ocurre antes.
Versión
Objetivo
Esfuerzo (h-persona, estimación)
Premios que refuerza
Qué recortar si hay retraso
V0 — MPP
Flujo completo con datos NASA reales para una región piloto
~60
Relevance, Best Use of Data
Reporte, mapa de calor, segunda alternativa personalizada
V1 — MVP competitivo
Validez científica visible e incertidumbre
~50
Best Use of Science, Local Impact, Presentation
Sensibilidad por umbrales, inglés
V2 — Avanzada
Resolución fina y personalización
~55
Best Use of Technology, Data
Todo; es opcional
V3 — Aspiracional
Proyecciones y calibración local
~90
Galactic Impact, Mission Concept
Todo; solo se muestra como hoja de ruta
V0 — Minimum Presentable Product
Funcionalidades:
1. Mapa con la región piloto; el usuario coloca un punto o dibuja un polígono y el sistema lo asigna a la celda precalculada más cercana (SMAP 9 km).
2. Perfil agroclimático histórico: temperatura, lluvia y humedad de raíz (series y climatología mensual).
3. Rotación actual: elegir entre plantillas (3 típicas de la región) o armar 3 temporadas con listas desplegables.
4. Prioridades: 5 controles deslizantes (agua, suelo, calor, erosión, economía) y restricciones (sin riego, cultivos excluidos).
5. Motor de reglas + scoring: genera 2 alternativas y las compara con la actual.
6. Comparador de tres rotaciones con puntaje, desglose por criterio y calendario de cobertura.
7. Panel "por qué": reglas activadas, indicadores usados, etiqueta de clase de dato.
8. Panel de fuentes y limitaciones, siempre visible.
Pantallas: landing, mapa + perfil, rotación y prioridades, comparador, fuentes.
Fuentes: POWER, IMERG y SMAP L4 precalculados para ~10-20 celdas; catálogo FAO curado a mano para 10-12 cultivos; SoilGrids precalculado por celda (si el tiempo no alcanza, tabla fija por celda).
Componentes: pipeline Python de precalculo → Parquet/JSON en el repo; API FastAPI (o funciones del mismo servicio) que ejecuta el motor; frontend React + MapLibre.
Riesgos: descarga SMAP lenta (mitigación: bajar un solo mes de prueba el viernes y escalar), reglas inválidas (revisión por un agrónomo), integración tardía (contratos con mocks desde la hora 0).
Criterios de aceptación: un usuario completa el flujo de punta a punta en menos de 3 minutos; cada cifra muestra su fuente; ninguna alternativa viola una regla dura; la demo funciona sin Internet.
Evidencia para jueces: video del flujo, tabla de fuentes con fechas, 10 casos de prueba de reglas.
V1 — MVP competitivo
• Repetición histórica con rango P10-P90 y "B supera a A en N de M años" (usa la serie ya precalculada).
• MODIS NDVI para suelo descubierto observado y para validar calendarios.
• Calendario de vulnerabilidad de tres capas (agua, calor, suelo descubierto con lluvia intensa).
• Análisis de sensibilidad a pesos («la recomendación se mantiene en 82 % de las variaciones», ejemplo de formato).
• Reporte imprimible/PDF y enlace compartible.
• Storytelling interactivo: scrollytelling de una historia de agricultor ficticio claramente etiquetado.
• Español e inglés.
• Expansión a 40-60 celdas del noreste.
Criterios de aceptación: pruebas de validación de la sección 3 ejecutadas y publicadas; documento de limitaciones; al menos una revisión de un experto agrícola documentada.
V2 — Avanzada (solo con V1 estable)
HLS (30 m) para NDVI dentro del polígono; SRTM para pendiente y índice de erosión más fino; editor de calendario de cultivos de cobertura; escenarios "¿qué pasa si?" con perturbaciones simples de clima (±1-2 °C, −20 % lluvia) etiquetados como sensibilidad y no como proyección; varios terrenos; modo de revisión para agrónomos.
V3 — Aspiracional (hoja de ruta, no código de la demo)
Proyecciones climatológicas (p. ej. NEX-GDDP-CMIP6, a confirmar), ECOSTRESS para estrés hídrico fino, GRACE como contexto de acuífero, calibración con rendimientos locales si un agricultor o institución los comparte, y un asistente que parafrasee explicaciones ya calculadas sin añadir agronomía nueva. Cada pieza se justifica solo si hay datos para validarla.
5. Arquitectura técnica
Decisión principal: un monolito modular con tres piezas: (1) un pipeline offline que descarga y precalcula datos NASA, (2) una API FastAPI que ejecuta el motor de recomendación sobre esos datos precalculados y (3) una SPA de React. No hay microservicios, no hay base de datos obligatoria y casi nada depende de una API externa en tiempo real.
Stack: alternativas y decisión
Capa
Opciones
Elegida
Por qué
Frontend
Next.js, Vite + React
Vite + React + TypeScript
No hace falta SSR; arranque rápido
UI
Tailwind + shadcn/ui, MUI
Tailwind + shadcn/ui
Componentes accesibles sin diseñar desde cero
Mapas
MapLibre GL, Leaflet
MapLibre GL JS
Dibujo de polígonos (terra-draw) y capas de celdas
Gráficas
Recharts, ECharts
ECharts
Mapa de calor calendario y bandas P10-P90
Backend
FastAPI, Node
FastAPI (Python)
Motor científico y pipeline comparten lenguaje
Procesamiento
Pandas, Xarray, GeoPandas
xarray + pandas + numpy en el pipeline; solo numpy/pandas en la API
Imagen de despliegue ligera
Persistencia
PostGIS, SQLite, archivos
Parquet/JSON versionados (SQLite solo si se guardan escenarios)
Cero infraestructura; reproducible
Despliegue
Lambda, Render/Fly, Vercel
Frontend estático (CloudFront o Vercel) + API en Render/Fly o Lambda con contenedor
Lo que el equipo ya opere; Lambda exige cuidar el tamaño del paquete
Arquitectura general
flowchart LR
  subgraph Offline[Pipeline offline - Python]
    A1[earthaccess: SMAP L4, IMERG] --> P[Precalculo: indicadores por celda y año]
    A2[POWER API] --> P
    A3[AppEEARS: MODIS NDVI] --> P
    A4[SoilGrids] --> P
    P --> D[(Parquet y JSON versionados)]
  end
  subgraph Online[Servicio online]
    API[FastAPI: perfil, motor de reglas, scoring] --> D
    API -. opcional .-> POW[POWER API en vivo]
  end
  UI[SPA React + MapLibre + ECharts] --> API
  UI --> FB[(Fallback: JSON estático de la demo)]
Flujo de datos y de una recomendación
sequenceDiagram
  participant U as Agricultor
  participant F as Frontend
  participant B as API
  participant M as Motor
  participant D as Datos precalculados
  U->>F: Dibuja polígono, elige rotación y prioridades
  F->>B: POST /v1/fields (geometría)
  B->>D: Celda y estadísticas del polígono
  B-->>F: field_id y perfil agroclimático
  F->>B: POST /v1/scenarios/compare
  B->>M: Reglas duras, enumeración, scoring por año
  M->>D: Indicadores por año y decena
  M-->>B: Rotaciones, puntajes, P10-P90, explicaciones
  B-->>F: ScenarioComparison
  F-->>U: Comparador, motivos, fuentes y confianza
Estructura del frontend
src/features/{map,profile,rotation,preferences,compare,explain,sources}, src/api/ (cliente generado desde OpenAPI), src/components/ui, src/i18n, src/state (Zustand). Cada pantalla trabaja contra el cliente de API, que puede apuntar a un servidor mock (MSW) desde la hora 0.
Estructura del backend y del motor
app/api (routers, esquemas Pydantic = contratos), app/domain (entidades), app/engine/{constraints,enumerate,indicators,scoring,replay,explain}, app/data (lectores Parquet/JSON con caché en memoria), app/config/thresholds.yaml (todos los umbrales), app/catalog/{crops.yaml,rules.yaml} (catálogo curado con referencias).
Módulo geoespacial
Dado un polígono: validar geometría y que caiga en la región soportada → intersección con la malla SMAP (EASE-2 9 km) → celda dominante y lista de celdas tocadas → estadísticas ponderadas por área para capas finas (NDVI, suelo). Se publica el área cubierta y la heterogeneidad para la etiqueta de confianza espacial.
Tiempo real vs. precalculado
Componente
Cuándo
Razón
Descarga y agregación de SMAP, IMERG, MODIS, SoilGrids
Precalculado
Descargas lentas, requieren credenciales y pueden fallar
Clima histórico POWER de una celda
Precalculado (en vivo como extra en V1)
Es rápido, pero no debe romper la demo
Enumeración y scoring de rotaciones
Tiempo real (< 1 s con numpy)
Depende de las prioridades del usuario
Sensibilidad (200 muestras de pesos)
Tiempo real, vectorizado
Cabe en ~1-2 s
Reporte PDF
Tiempo real en el cliente (V1)
Evita dependencias en servidor
Caché y manejo de fallos
1. Todos los datos de la demo viven en el repositorio (data/precomputed/), con un manifest.json (fuente, versión, fecha de descarga, hash).
2. La API lee solo archivos locales; POWER en vivo es opcional y tiene timeout de 3 s con retroceso a los datos precalculados.
3. El frontend incluye un modo demo estático: JSON con respuestas de 3 escenarios reales precalculados, activable con ?demo=1, que funciona sin servidor ni Internet.
4. Si una fuente falta para una celda, el criterio asociado se desactiva y la interfaz muestra un aviso (sección 3).
5. Los errores de integración externos jamás llegan al usuario como pantalla en blanco: siempre hay estado de error con salida a la demo estática.
Seguridad y privacidad
Los polígonos son datos de ubicación de personas. En V0-V1 no hay cuentas ni se guardan polígonos en el servidor: el enlace compartible codifica los parámetros en la URL. CORS restringido al dominio del frontend, límite de tasa en la API, validación estricta de la geometría (número de vértices, área máxima), credenciales de Earthdata solo en variables de entorno del pipeline y nunca en el repositorio.
Despliegue, observabilidad y pruebas
CI de GitHub: lint + pruebas + construcción del frontend; despliegue automático de main. Logging estructurado JSON con identificador de solicitud, endpoint /health que reporta la versión del manifest de datos y tiempos del motor. La estrategia de pruebas está en la sección 10.
Estructura recomendada del repositorio
rotasat/
  README.md  DATA_SOURCES.md  LIMITATIONS.md  LICENSE
  data/precomputed/{cells,climate,soil,ndvi,manifest.json}
  pipeline/        # Python: descarga y precalculo (earthaccess, AppEEARS)
  backend/app/     # FastAPI + motor (engine, catalog, config)
  frontend/src/    # React + TypeScript
  contracts/       # openapi.yaml + ejemplos JSON
  tests/{unit,integration,golden}/
  docs/            # arquitectura, validación, guión de demo
  .github/workflows/
6. Diseño de interfaz y experiencia de usuario
Principio visual: claridad científica antes que efectos. Paleta sobria (tierra, verde, azul agua), tipografía legible, cada gráfica con unidades y fuente, y un color distinto por clase de dato (observación NASA, derivado, estimación, recomendación). Lenguaje claro, pensado para un agricultor y no para un científico.
Navegación
flowchart LR
  L[1 Landing] --> M[2 Mapa y terreno]
  M --> P[3 Perfil agroclimático]
  P --> R[4 Rotación actual y prioridades]
  R --> C[5 Comparador de 3 rotaciones]
  C --> E[6 Explicación por rotación]
  C --> S[7 Fuentes y confianza]
  C --> F[8 Reporte]
  C -. ajustar pesos .-> R
Pantallas
#
Pantalla
Objetivo
Componentes y datos
Acciones
Estados de carga/error
Backend
Versión
1
Landing
Explicar el problema y el valor en 20 s
Titular, 3 beneficios, botón "Probar con el caso piloto"
Entrar a la demo
Estática
Ninguno
V0 (scrollytelling en V1)
2
Mapa y terreno
Ubicar el terreno
Mapa, dibujo de polígono, capa de celdas, área y huella de celda SMAP
Dibujar, buscar, usar punto de ejemplo
Esqueleto; error "fuera de región soportada"
POST /v1/fields
V0
3
Perfil agroclimático
Mostrar condiciones históricas
Series y climatología de temperatura, lluvia, humedad; tarjetas de vulnerabilidad; etiquetas de clase
Cambiar periodo, ver fórmula
Esqueleto; datos parciales con aviso
GET /v1/fields/{id}/profile
V0 (calendario de vulnerabilidad V1)
4
Rotación y prioridades
Capturar cultivos, objetivos y restricciones
Plantillas, selector de 3 temporadas, 5 deslizadores, interruptores (sin riego, exclusiones)
Editar, restablecer
Validación en línea
GET /v1/crops
V0
5
Comparador
Comparar actual vs. 2 alternativas
Tres columnas, puntaje total, desglose por criterio, calendario de cobertura, rango P10-P90 y "gana N de M años" (V1)
Mover pesos y ver el cambio al instante
Spinner < 2 s; error con salida a demo estática
POST /v1/scenarios/compare
V0 (bandas V1)
6
Explicación
Responder "por qué"
Reglas activadas, indicadores, riesgos y beneficios cualitativos con referencia
Ver detalle de un criterio
Texto estático si falla
Incluido en la comparación
V0
7
Fuentes y confianza
Transparencia
Tabla de fuentes, resolución, fechas, etiqueta de confianza espacial y límites
Abrir enlaces
Estática
GET /v1/sources
V0
8
Reporte
Llevarse la decisión
Resumen de una página con supuestos
Descargar PDF, copiar enlace
Generación en cliente
Ninguno
V1
Wireframe de la pantalla 5 (comparador)
+--------------------------------------------------------------------------+
| RotaSat   Terreno: 12.4 ha, celda SMAP 9 km          [ES|EN]  [Fuentes]  |
+----------------------+--------------------------------+------------------+
| PRIORIDADES          | A Actual    B Alternativa  C Alternativa            |
| Agua        [====--] | 0.48        0.61           0.57                     |
| Suelo       [===---] | rango 0.31-0.62  0.47-0.70  0.44-0.69   (V1)        |
| Calor       [==----] | Estrés hídrico   [#### ]  [##    ]  [###   ]          |
| Erosión     [=-----] | Suelo desnudo  [#### ]  [#     ]  [##    ]          |
| Economía    [=-----] | Calendario: E F M A M J J A S O N D (barras)        |
| [] Sin riego         | [Por qué B?]  [Por qué C?]  Confianza: media (celda 9 km)|
+----------------------+--------------------------------------------------+
| Datos NASA: SMAP L4 · IMERG · POWER · MODIS · Estimaciones, no medición   |
+--------------------------------------------------------------------------+
Reglas de interfaz que protegen la validez
• Cada cifra lleva una etiqueta de clase y un enlace a su fuente.
• Nunca se muestra un valor sin su rango o sin decir qué celda lo respalda.
• Las alternativas se llaman "opciones a explorar", no "lo que debes hacer".
• Los beneficios de leguminosas y coberturas aparecen como "potencial" con su condición.
• Accesibilidad: contraste suficiente, navegación con teclado, texto alternativo en gráficas y no depender solo del color.
7. Modelo de datos y contratos de API
Los contratos viven en contracts/openapi.yaml y se generan desde los esquemas Pydantic. Frontend y backend se desarrollan en paralelo: el frontend usa un servidor mock (MSW) con los JSON de ejemplo de esta sección desde la hora 0.
Entidades
Entidad
Campos esenciales (unidad)
Relaciones
Location
lat, lon (grados WGS84), cell_id (celda SMAP EASE-2 9 km)
1 Field → 1+ Location
Field
id, geometry (GeoJSON Polygon), area_ha, centroid, spatial_confidence (alta, media, baja)
tiene SoilProfile, ClimateObservation, RotationScenario
SoilProfile
clay_pct, sand_pct, silt_pct, soc_g_kg, ph, bulk_density_kg_dm3, depth_cm, p10/p90 por variable, source_id
pertenece a Field
ClimateObservation
date, tmax_c, tmin_c, precip_mm, sm_root_m3m3, sm_root_pct, source_id
pertenece a Location
EnvironmentalIndicator
name, year, period, value, unit, class (observation, derived, estimate), formula_id
deriva de ClimateObservation
Crop
id, name, family, type (cultivo, cobertura, barbecho), cycle_days, legume (bool)
tiene CropRequirements
CropRequirements
tmin_kill_c, t_opt_min_c, t_opt_max_c, tmax_critical_c, ph_min, ph_max, texture_ok[], kc_by_stage[], sowing_window, reference
pertenece a Crop
Rotation
id, slots[] (cultivo y temporada), cycle_len, source (actual, generada)
usada por RotationScenario
RotationScenario
rotation_id, field_id, scores_by_year[], median, p10, p90, breakdown{}
evaluada por RiskAssessment
FarmerPreferences
weights{water,soil,heat,erosion,economy} (suma 1), no_irrigation (bool), excluded_crops[], economy_rating{crop:1-5}
entrada de ScenarioComparison
RiskAssessment
water_stress_frac, heat_days, dry_spell_max, bare_soil_frac, erosion_index, vulnerable_periods[]
pertenece a RotationScenario
ScenarioComparison
field_id, scenarios[3], win_rate{}, sensitivity{}, confidence, data_gaps[]
agrega RotationScenario
EvidenceSource
id, name, org, url, resolution, period, accessed_at, license
referenciada por todo
RecommendationExplanation
scenario_id, rules_fired[], indicator_refs[], benefits[] (cualitativos), caveats[]
pertenece a RotationScenario
Endpoints V0 y V1
Método y ruta
Objetivo
Request
Response
Validaciones y errores
Dependencias
Ver.
POST /v1/fields
Registrar terreno y asignar celda
{geometry}
Field
Polígono válido, ≤ 500 ha, ≤ 200 vértices. 422 geometría inválida; 404 OUT_OF_REGION
Malla de celdas
V0
GET /v1/fields/{id}/profile
Perfil agroclimático
—
series, climatología, EnvironmentalIndicator[], SoilProfile
404 FIELD_NOT_FOUND. Datos parciales con data_gaps[]
Parquet
V0
GET /v1/crops
Catálogo para formularios
?region=
Crop[] con requisitos
—
crops.yaml
V0
POST /v1/scenarios/compare
Comparar actual + 2 alternativas
{field_id, current_rotation, preferences}
ScenarioComparison
Pesos suman 1 ± 0.01 (422); cultivo inexistente (422); ninguna alternativa válida → 200 con no_valid_alternatives y motivo
Motor, datos
V0
GET /v1/sources
Fuentes y atribuciones
—
EvidenceSource[]
—
manifest.json
V0
GET /health
Estado y versión de datos
—
{status, data_manifest_version}
—
—
V0
GET /v1/fields/{id}/vulnerability
Calendario de tres capas
?crop=
decenas con frecuencias
404 si no hay NDVI
MODIS precalculado
V1
POST /v1/scenarios/sensitivity
Estabilidad del ranking
{comparison_id, n}
rank1_share{}
n ≤ 1000
Motor
V1
Ejemplo de solicitud y respuesta (valores ilustrativos, no verificados)
// POST /v1/scenarios/compare
{
  "field_id": "fld_demo_001",
  "current_rotation": ["maiz", "maiz", "sorgo"],
  "preferences": {
    "weights": {"water": 0.35, "soil": 0.30, "heat": 0.15, "erosion": 0.10, "economy": 0.10},
    "no_irrigation": true,
    "excluded_crops": [],
    "economy_rating": {"maiz": 4, "sorgo": 3, "frijol": 3, "avena": 2}
  }
}
{
  "field_id": "fld_demo_001",
  "confidence": {"spatial": "media", "note": "Celda SMAP de 9 km; heterogeneidad del polígono baja"},
  "scenarios": [
    {"id": "A", "label": "Actual", "slots": ["maiz", "maiz", "sorgo"],
     "median": 0.48, "p10": 0.31, "p90": 0.62,
     "breakdown": {"water": 0.40, "heat": 0.55, "soil": 0.45, "erosion": 0.50}},
    {"id": "B", "label": "Con leguminosa y cobertura", "slots": ["frijol", "maiz", "cobertura_avena"],
     "median": 0.61, "p10": 0.47, "p90": 0.70,
     "explanation": {
       "rules_fired": ["ROT-LEG-01", "SOIL-COVER-02"],
       "benefits": [{"text": "Potencial de aporte de nitrógeno; depende de manejo", "ref": "FAO"}],
       "caveats": ["Estimación por celda de 9 km; no medición de la parcela"]}}
  ],
  "win_rate": {"B_vs_A": "9/11"},
  "data_gaps": []
}
Para no mezclar valores reales con ilustrativos, los archivos de ejemplo del repositorio llevan el campo "_illustrative": true, y el modo demo usa solo respuestas generadas por el motor sobre datos reales.
8. Equipo de seis, cronograma y backlog
Distribución del equipo
Se mantiene la propuesta de seis roles, con un ajuste: el Tech Lead también es dueño del despliegue y de la integración, y el storytelling lo comparten FE-A (visual) y SCI (rigor), para que nadie quede dedicado a "la presentación" mientras el producto se retrasa.
Rol
Responsabilidades
Primeras tareas
Puede avanzar con mocks
Se integra con los demás
TL: arquitectura, integración y despliegue
Repo, CI, despliegue, revisión de PR, decisiones, reloj del equipo
DEVOPS-001, BE-001 (con BE), INT-001
Todo el despliegue (con la app vacía)
Desde H2; integra a H10 y a H28
FE-A: UX y pantallas
Landing, rotación y prioridades, comparador, explicación, reporte
UX-001, FE-001, FE-002
Todo (MSW con ejemplos del contrato)
H10 con el motor real
FE-B: mapa y visualización
Mapa, polígono, celdas, perfil agroclimático, calendario de vulnerabilidad
MAP-001, MAP-002
Series de ejemplo; polígono sin backend
H10 con datos reales
BE: API y persistencia
Contratos, FastAPI, lectura de datos, validaciones
BE-001, BE-002, BE-003
Respuestas fijas desde archivos
H6 con DATA; H10 con SCI
DATA: pipeline NASA
earthaccess, AppEEARS, POWER, SoilGrids, precalculo
DATA-001, DATA-002, DATA-004
Datos sintéticos con el mismo esquema (solo hasta H6)
H6: entrega primeras celdas reales
SCI: motor y validación científica
Catálogo, reglas, indicadores, scoring, explicaciones, validaciones, contacto con un agrónomo
SCI-001, SCI-002, SCI-003
Series sintéticas para pruebas unitarias
H6 con datos reales; H10 con API
Si alguien se bloquea: pide ayuda en el canal con el formato "bloqueado en X, intenté Y, necesito Z"; pasados 45 minutos sin avance, el TL reasigna. Regla de revisión: ningún PR espera más de 30 minutos; si es un PR de contratos, lo aprueban BE y FE-A.
Cronograma por bloques
Todas las horas son relativas: H0 = inicio del hackathon (sábado 14 nov, apertura del envío 9:00 hora local). La hora oficial de cierre del envío no está verificada; confirmarla con el Local Lead y definir T = cierre. Si T es antes de H36, comprimir los bloques V1 de modo que la congelación sea T − 9 h.
Bloque
Horas
Objetivo
Hito o decisión
Capacidad efectiva
Preparación (mié-vie)
—
Leer el reto completo y las guías 2026 (se publican el 13 nov); cuentas Earthdata; catálogo de cultivos en papel; contactar a un agrónomo; confirmar con el Local Lead qué se puede adelantar
Decisión: región piloto (la elige TL con SCI)
Sin código hasta confirmar reglas
1. Arranque y contratos
H0-H2
Repositorio, contratos congelados, mocks, tablero de issues
Contratos v1 congelados en H2
100 %
2. Construcción de V0 en paralelo
H2-H10
Cada rol construye su porción contra mocks
DATA entrega las 3 primeras celdas reales en H6
90 %
3. Integración 1
H10-H12
Flujo completo con 1 celda real
Gate G1 (H12): si no hay flujo de punta a punta, V1 se reduce a la mitad
100 %
4. V0 completo
H12-H18
10-20 celdas, 3 rotaciones, panel de fuentes; primer turno de descanso (3 personas)
Gate G2 (H18): V0 presentable y desplegado
60 %
5. Descanso rotativo + trabajo ligero
H18-H24
Segundo turno de descanso; tareas de documentación y pruebas
—
50 %
6. V1
H24-H32
Repetición histórica, NDVI, vulnerabilidad, sensibilidad, reporte, i18n
Punto de decisión: cada ítem V1 sin avance en H30 se abandona
85 %
7. Congelación de funciones
H32
Solo errores y pulido
Gate G3: no entran funciones nuevas
—
8. Validación, demo y entrega
H32-H36
Validaciones SCI, pruebas offline, README, video, capturas, envío
Gate G4: envío hecho ≥ 2 h antes del cierre T
100 %
Camino crítico: DATA-004 (SMAP precalculado) → BE-003 (lectores) → SCI-003/005 (indicadores y scoring) → BE-004 (compare) → FE-003 (comparador) → INT-001 → DEMO-002 (video). Todo lo demás se paraleliza detrás de mocks.
Si falla una fuente: SMAP lento → usar GWETROOT de POWER como humedad de raíz y declararlo; IMERG lento → PRECTOTCORR de POWER; AppEEARS caído → se omite la capa NDVI y se anuncia; SoilGrids caído → tabla de suelo regional fija. Si el motor de recomendación no funciona a H20: el comparador muestra tres rotaciones preevaluadas a mano con las mismas reglas, claramente etiquetadas, mientras SCI repara el motor.
Backlog accionable (copiable a GitHub Projects)
Definición de terminado para todo ítem: código en main vía PR revisado, pruebas relevantes verdes, documentación mínima en el PR, desplegado o visible en el entorno de integración y criterio de aceptación comprobado. Estimaciones en horas-persona; son aproximaciones, no compromisos.
ID
Tarea y resultado verificable
Resp.
Ver.
h
Depende de
Criterio de aceptación
DEVOPS-001
Repo, estructura, CI (lint + pruebas), reglas de rama
TL
V0
2
—
CI corre en cada PR
BE-001
openapi.yaml + esquemas Pydantic + JSON de ejemplo
BE+TL
V0
4
—
Contratos congelados y publicados en H2
FE-001
Scaffold Vite/TS/Tailwind + servidor mock MSW
FE-A
V0
2
BE-001
npm run dev muestra pantalla con datos mock
UX-001
Tokens visuales y guía de etiquetas por clase de dato
FE-A
V0
3
—
Hoja de estilo aplicada en 2 pantallas
DATA-001
Confirmar catálogos y variables; DATA_SOURCES.md
DATA
V0
2
—
Cada fuente con enlace, resolución y licencia verificados
DATA-002
Cuenta Earthdata y prueba de earthaccess
DATA
V0
1
—
Descarga de un archivo SMAP de prueba
DATA-003
Malla de 10-20 celdas del piloto (GeoJSON)
DATA+SCI
V0
2
DATA-001
Celdas visibles en mapa
DATA-004
SMAP L4 humedad de raíz diaria 2015-2025 por celda → Parquet
DATA
V0
8
DATA-002, DATA-003
Sin huecos no documentados; entra en manifest.json
DATA-005
POWER diario por celda → Parquet
DATA
V0
3
DATA-003
Unidades verificadas en prueba
DATA-006
IMERG diario por celda → Parquet
DATA
V0
6
DATA-003
Correlación con POWER lluvia calculada
DATA-007
SoilGrids por celda (varias profundidades) → JSON
DATA
V0
3
DATA-003
Incluye cuantiles de incertidumbre
DATA-008
MODIS NDVI por celda vía AppEEARS
DATA
V1
5
DATA-003
Serie 2015-2025 de 16 días
DATA-009
Validaciones de calidad (rangos, huecos, unidades) y manifest
DATA
V0
3
DATA-004..007
Informe de calidad en CI
SCI-001
Catálogo de 10-12 cultivos con requisitos y referencia
SCI
V0
5
—
Cada valor con fuente (FAO u otra)
SCI-002
Reglas duras y de secuencia + revisión de un agrónomo
SCI
V0
5
SCI-001
Revisión registrada en docs/
SCI-003
Indicadores HD, P−ET0, DS, SMP, WS, BS, EL como funciones puras
SCI
V0
8
—
Pruebas con series sintéticas conocidas
SCI-004
Enumeración y filtrado de rotaciones
SCI
V0
4
SCI-002
Ninguna alternativa viola reglas (prueba)
SCI-005
Scoring, normalización y desglose
SCI
V0
5
SCI-003
Pruebas de monotonicidad
SCI-006
Explicaciones (reglas e indicadores → texto)
SCI
V0
4
SCI-005
Cada recomendación trae reglas, fuente y reservas
SCI-007
Repetición histórica y P10-P90
SCI
V1
4
SCI-005
"B supera a A en N de M años" calculado
SCI-008
Sensibilidad de pesos y umbrales
SCI
V1
3
SCI-007
rank1_share reproducible
SCI-009
Validaciones: año seco, SMAP vs NDVI, POWER vs estación
SCI+DATA
V1
6
DATA-008
Informe docs/validacion.md con resultados y límites
BE-002
FastAPI con endpoints mock
BE
V0
3
BE-001
Mock responde igual que el contrato
BE-003
Lectores de datos y asignación polígono → celda
BE
V0
5
DATA-004
Polígonos de prueba caen en la celda esperada
BE-004
POST /v1/scenarios/compare con el motor real
BE
V0
4
BE-003, SCI-005
Responde < 1 s
BE-005
Validaciones, errores, CORS, límite de tasa
BE
V0
3
BE-002
Casos extremos devuelven 4xx claros
BE-006
/health, /v1/sources, logging
BE
V0
2
BE-002
/health muestra versión del manifest
MAP-001
Mapa, dibujo de polígono y capa de celdas
FE-B
V0
6
FE-001
El usuario dibuja y ve su celda
MAP-002
Perfil agroclimático (series, climatología, tarjetas)
FE-B
V0
6
BE-002
3 gráficas con unidades y fuentes
MAP-003
Calendario de vulnerabilidad de tres capas
FE-B
V1
5
SCI-003
Muestra frecuencias por decena
FE-002
Pantalla de rotación y prioridades
FE-A
V0
6
FE-001
Validación en línea; envía contrato correcto
FE-003
Comparador con desglose y calendario de cobertura
FE-A
V0
8
FE-002
Cambiar un peso actualiza en < 2 s
FE-004
Explicación y panel de fuentes y confianza
FE-A
V0
4
FE-003
Toda cifra con etiqueta y enlace
FE-005
Modo demo estático ?demo=1
FE-A
V0
3
BE-004
Funciona sin red
FE-006
i18n ES/EN
FE-A
V1
3
FE-004
Todas las cadenas externalizadas
FE-007
Reporte PDF en el cliente
FE-A
V1
4
FE-004
PDF de 1 página con supuestos
UX-002
Landing con propuesta de valor
FE-A
V0
4
UX-001
Explica problema y valor en 20 s
UX-003
Scrollytelling de historia ficticia (etiquetada)
FE-A+SCI
V1
5
UX-002
La historia usa solo datos del piloto
DEVOPS-002
Despliegue de frontend y API
TL
V0
4
BE-002, FE-001
URL pública con mock
INT-001
Integración 1: flujo completo con 1 celda real
TL
V0
2
BE-004, FE-003
Gate G1 cumplido
TEST-001
Pruebas doradas del motor (casos fijos)
SCI
V0
4
SCI-005
Salidas estables en CI
TEST-002
Prueba de flujo con Playwright
FE-B
V0
3
INT-001
Flujo completo verde en CI
TEST-003
Pruebas de contrato (esquema vs respuestas)
BE
V0
2
BE-001
Falla si una respuesta rompe el contrato
DEMO-001
Guion y storyboard del video
FE-A+SCI
V0
3
—
Guion aprobado por el equipo
DEMO-002
Grabación y edición del video
FE-A
V0
6
G2
Video dentro del límite oficial
DEMO-003
README, LIMITATIONS, DATA_SOURCES, capturas, descripción
TL+SCI
V0
5
—
Un tercero ejecuta el proyecto con el README
DEMO-004
Prueba offline y 3 ensayos del pitch
TL
V0
3
G3
Demo exitosa sin red
Pueden empezar en paralelo desde H0: DEVOPS-001, BE-001, UX-001, DATA-001/002, SCI-001/003, DEMO-001.
9. Estrategia de premios, diferenciación, caso piloto y demo
La apuesta es una solución coherente que compita bien en validez científica y uso de datos, y que sea comprensible para un agricultor. Las definiciones son las de 2025 (no hay confirmación de que 2026 las cambie; revisar la guía del 13 nov). Ninguna funcionalidad garantiza un premio.
Premios: exigencias, respuesta y puntos débiles
Premio
Qué exige
Qué aporta RotaSat
Evidencia a presentar
Debilidad que vería un juez
Cómo reducirla
Evitar afirmar
Best Use of Science
Uso válido de la ciencia y del método científico
Indicadores definidos con fórmulas, reglas con referencia, repetición histórica, sensibilidad, validaciones explícitas
docs/validacion.md, tabla de supuestos, análisis de sensibilidad, revisión de un agrónomo
Sin datos de rendimiento no se prueba mejora agrícola; umbrales de diseño
Declararlo como límite, mostrar sensibilidad a umbrales
"Aumenta el rendimiento X %"; "predice"
Best Use of Data
Hacer accesibles los datos espaciales o usarlos de forma única
Cinco fuentes NASA que cambian decisiones distintas; pipeline reproducible; tratamiento explícito de resoluciones
Manifest de datos, DATA_SOURCES.md, código del pipeline, gráfica de qué dato afecta qué puntaje
"Los datos adornan la interfaz"
Mostrar para cada recomendación qué indicador la causó; prueba de que sin SMAP cambia el ranking
Precisión de parcela con datos de 9 km
Local Impact
Mayor potencial de impacto local
Región piloto concreta, idioma local, restricciones reales (sin riego), catálogo regional
Entrevista o validación con alguien del sector, caso piloto, versión en español
Sin usuarios reales validados
Una conversación con un agrónomo o productor antes del domingo; no inventar testimonios
Nombrar agricultores reales o atribuirles prácticas sin evidencia
Best Use of Storytelling
Contar bien la historia (definición textual no verificada)
Historia ficticia etiquetada que conecta satélite, suelo y decisión
Video, scrollytelling
Que el relato oculte las limitaciones
Incluir una escena "qué no sabemos"
Presentar el personaje como real
Galactic Impact
Potencial de mejorar la vida en la Tierra o el universo
Método replicable a cualquier región con los mismos datasets globales
Hoja de ruta de V2/V3 y arquitectura portable
Es el menos respaldado por el MVP
Presentarlo como potencial de replicación, no como logro
Cifras de impacto global
Matriz de funcionalidades contra premios
Fuerte = contribución directa; algo = contribución indirecta. Es juicio del equipo, no una medición.
Funcionalidad
Science
Data
Local
Story
Galactic
Repetición histórica con "gana N de M años"
Fuerte
Algo
—
Algo
—
Etiquetas de clase de dato y confianza espacial
Fuerte
Fuerte
—
Algo
—
Sensibilidad a prioridades y umbrales
Fuerte
—
Algo
—
—
Detección de suelo descubierto con lluvia intensa
Algo
Fuerte
Algo
Algo
—
Piloto regional en español, restricción "sin riego"
—
—
Fuerte
Algo
—
Scrollytelling y video
—
—
Algo
Fuerte
—
Pipeline portable a otras regiones
Algo
Fuerte
—
—
Algo
Diferenciación e innovación
Ya está razonablemente resuelto: mapas agroclimáticos con datos satelitales y paneles de monitoreo de campo (por ejemplo NASA Acres y FutureFarmNow). No lo vendemos como innovación.
Oportunidad abierta (hipótesis a comprobar): una herramienta ligera y explicable de comparación de rotaciones que se evalúe contra el clima real de cada año y sea honesta sobre incertidumbre y resolución. No hice una revisión exhaustiva de todo el mercado: el equipo debe confirmarlo con 20 minutos de búsqueda el viernes.
Evaluación de los diferenciadores (1-5; juicio del equipo):
Diferenciador
Novedad
Utilidad
Viabilidad
Solidez
Demo
Decisión
1. Repetición histórica de rotaciones contra el clima real de cada año
4
4
4
4
4
MVP (V1)
2. Etiquetas de clase de dato y "confianza espacial" visibles
3
3
5
5
4
MVP (V0)
3. Estabilidad de la recomendación frente a cambios de prioridades
3
4
4
4
4
MVP (V1)
4. Calendario de suelo descubierto con lluvia intensa
3
4
3
3
4
V1 si hay tiempo
5. Explicación con reglas citadas y reservas explícitas
2
4
5
5
3
MVP (V0); es calidad, no novedad
Región piloto
Criterio
Principal: noreste de México (temporal en Tamaulipas / Nuevo León)
Alternativa: Bajío (Guanajuato)
Datos NASA
Misma cobertura global en ambas
Igual
Cultivos relevantes
Sorgo y maíz de temporal (confirmar con SIAP)
Maíz, sorgo, trigo y hortalizas con riego (confirmar con SIAP)
Problema climático
Sequías y calor (el equipo ya conoce la región)
Estrés del acuífero; el riego complica el modelo
Validación con expertos
Más fácil si hay contactos locales
Depende de contactos
Facilidad de explicar
Alta: "sin riego, el agua es la lluvia"
Media
Es una hipótesis de trabajo; la decisión final se toma al verificar SIAP y SoilGrids para las celdas.
Escenario de demostración (a completar con datos verificados)
1. Terreno: polígono de 10-15 ha en una celda SMAP del noreste de México, marcado como ejemplo, no como finca real.
2. Datos históricos: SMAP L4 (2015-2025), IMERG y POWER (2001-2025 o más), SoilGrids para esa celda.
3. Problema a detectar: el que muestren los datos. Hipótesis a comprobar: frecuencia de estrés hídrico en la siembra de primavera y periodos de suelo descubierto entre ciclos. No se afirma nada hasta ver el resultado.
4. Rotación actual: plantilla ilustrativa (por ejemplo sorgo-sorgo-maíz) etiquetada como "ejemplo"; no se atribuye a un agricultor real.
5. Alternativas: una con leguminosa y cobertura, otra de bajo consumo de agua, ambas generadas por el motor.
6. Indicadores: estrés hídrico, días de calor, suelo descubierto, índice de erosión y puntaje con rango.
7. Conclusiones justificadas: "con prioridades X, la alternativa B puntuó más en N de M años históricos".
8. A verificar antes de afirmar: calendarios con SIAP, reglas con un agrónomo, concordancia SMAP-NDVI y POWER-estación.
Conclusiones que no estarán justificadas: rendimientos, ingresos, "mejora del suelo en X %" y cualquier garantía para una parcela concreta.
Hilo narrativo para jueces y video
1. Un productor ficticio (etiquetado) de temporal enfrenta años más secos y calurosos.
2. Dibuja su terreno; el satélite muestra 10 años de su zona (con la salvedad de los 9 km).
3. El sistema detecta periodos de vulnerabilidad.
4. Compara su rotación con dos alternativas y muestra por qué.
5. Él cambia sus prioridades y ve cómo cambia el resultado.
6. Escena final: "qué no sabemos" y cómo se validaría con productores reales.
10. Pruebas, riesgos, entregables y evaluación crítica
Estrategia de pruebas
Dos preguntas distintas: ¿el código hace lo que dice? (verificación, con pruebas automatizadas) y ¿las conclusiones agronómicas son correctas? (validación, con contraste externo y un experto). Pasar la primera no prueba la segunda.
Área
Prueba concreta
Caso extremo
Tipo
Integración de datos
Cada Parquet cumple esquema, unidades y rangos (T entre −50 y 60 °C, humedad 0-1 m3/m3)
Archivo con huecos o valores de relleno (p. ej. −9999 de SMAP)
Verificación
Consistencia temporal
Sin días duplicados; zona horaria UTC documentada
Año bisiesto, día faltante
Verificación
Resolución espacial
Polígonos conocidos caen en la celda esperada
Polígono en el borde de dos celdas; polígono fuera de la región
Verificación
Valores faltantes
Criterio asociado se desactiva y los pesos se renormalizan
Falta SMAP completo; falta NDVI
Verificación
Conversión de unidades
mm/d, °C, m3/m3 con casos numéricos conocidos
Mezcla K y °C
Verificación
Cálculo de indicadores
Series sintéticas con respuesta conocida (p. ej. 5 días > T_cr → HD = 5)
Serie vacía, serie constante
Verificación
Restricciones agronómicas
Ninguna alternativa repite familia sin intervalo; ninguna usa un cultivo letal para la zona
Catálogo con un solo cultivo válido
Verificación
Scoring
Monotonicidad: empeorar un indicador no sube el puntaje; pesos suman 1
Un peso en 1 y el resto en 0; pesos negativos (rechazo)
Verificación
Sensibilidad
Resultado estable ante ±20 % en umbrales; el ranking cambia si se invierte una prioridad extrema
Empate exacto de puntajes
Verificación
Explicabilidad
Cada recomendación trae ≥ 1 regla, ≥ 1 indicador y ≥ 1 reserva
Regla sin referencia (debe fallar CI)
Verificación
API
Pruebas de contrato contra OpenAPI; errores 4xx claros
Polígono con 10 000 vértices; JSON mal formado
Verificación
Frontend y flujo
Playwright recorre landing → comparador; sin errores de consola
Cambio rápido de pesos; red lenta
Verificación
Demo sin red
?demo=1 con el dispositivo en modo avión
Recarga a mitad de la demo
Verificación
Validez agronómica
Un agrónomo revisa rules.yaml y los 3 resultados de la demo
Desacuerdo del experto: se corrige la regla o se declara como supuesto
Validación
Validez científica de indicadores
Sequía documentada detectada; SMAP vs NDVI; POWER vs estación
Zona con poca correlación: se informa
Validación
Matriz de riesgos
Probabilidad e impacto son juicio del equipo (A alta, M media, B baja).
Riesgo
Prob.
Impacto
Señal de alerta
Prevención
Contingencia
APIs lentas o caídas
A
A
Descarga SMAP > 30 min por año
Pipeline offline y reintentos; empezar a H0
Datos precalculados + modo demo estático
Datasets incompatibles (grillas, tiempos)
M
A
Series de distinta longitud
Contrato común por celda y día
Reducir a POWER + SMAP
Complejidad geoespacial
M
M
Polígono mal asignado
Celdas discretas en V0, sin raster pesado
Solo selección de punto
Falta de datos locales
A
M
SoilGrids sin cuantiles
Etiquetas de confianza
Suelo regional fijo, declarado
Rotaciones inválidas
M
A
Alternativa con cultivo letal
Reglas duras con pruebas
Catálogo reducido a 6 cultivos seguros
Errores de modelado
M
A
Rankings que cambian sin razón
Pruebas doradas y sensibilidad
Mostrar solo puntajes por criterio
Falta de experiencia agrícola
A
A
Reglas dudosas
Contactar agrónomo antes del sábado
Declarar reglas como "supuestos de diseño"
Integración tardía
M
A
Mock y real divergen
Contratos congelados en H2; G1 en H12
Reducir V1 a la mitad
Scope creep
A
M
Tareas fuera del backlog
Congelación G3; V2 solo con V1 estable
El TL rechaza el PR
Problemas de despliegue
M
A
Primer despliegue en H20
DEVOPS-002 antes de H8
Frontend estático en CDN con demo
Falta de tiempo
A
A
G1 o G2 tarde
Gates y recortes definidos
Entregar V0 pulida
Demo poco convincente
M
A
Ensayo > 3 min
Guion y 3 ensayos
Video grabado como respaldo
Versión totalmente demostrable con datos reales precalculados: es la arquitectura base; el modo ?demo=1 sirve tres escenarios generados con el motor sobre datos reales y funciona sin red ni API.
Entregables (a verificar contra la guía 2026 del 13 nov)
[ ] Proyecto enviado en la plataforma antes del cierre, con casilla de aceptación de términos marcada
[ ] Demo (obligatoria según la guía 2025); formato y duración por confirmar
[ ] Repositorio público (código desarrollado en el evento, con licencia abierta)
[ ] README, DATA_SOURCES.md (atribuciones), LIMITATIONS.md, instrucciones de ejecución
[ ] Demo desplegada y respaldo estático
[ ] Capturas, descripción del problema y solución, tecnologías, evidencia de validación
[ ] Todos los miembros registrados en el mismo Local Event
Estructura del README: 1) problema en 3 líneas; 2) demo y video; 3) qué hace (y qué no); 4) datos NASA usados y para qué; 5) cómo funciona (diagrama); 6) validación y límites; 7) ejecutar en 3 comandos; 8) estructura del repo; 9) hoja de ruta; 10) equipo y atribuciones.
Guión del video (estructura, ajustar a la duración oficial): gancho humano (15 s) → problema y por qué satélites (20 s) → demo del flujo (60 s) → cómo sabemos que es científicamente válido (30 s) → límites y siguientes pasos (20 s) → cierre (10 s).
Evaluación crítica: el jurado escéptico
Pregunta del jurado
Respuesta honesta
Corrección propuesta
¿Resolvemos el reto?
Sí en el flujo (tres rotaciones, prioridades, explicación); la lectura del reto no está verificada contra la página oficial
Leer el reto completo el 13-14 nov y ajustar
¿Cuál es el aporte científico?
Comparación explicable de rotaciones evaluadas contra clima real, con incertidumbre
Hacer visible la repetición histórica y la sensibilidad
¿Los datos NASA deciden o decoran?
Deciden en indicadores de estrés y cobertura; si el ranking no cambia sin SMAP, es decorativo
Prueba "con/sin SMAP" y mostrarla
¿Las rotaciones tienen fundamento?
Reglas de FAO y bibliografía; sin experto son supuestos
Revisión por un agrónomo y etiquetar los supuestos
¿Qué es difícil de defender ante un experto agrícola?
Umbrales de estrés, normalizaciones y pesos
Exponerlos como parámetros y mostrar sensibilidad
¿Usamos IA, predicción u optimización sin justificar?
No: ni ML ni "gemelo digital". El único término delicado es "optimización"; es enumeración + scoring
No usar esas palabras en la presentación
¿Se puede construir en el tiempo?
V0 sí (~60 h); V1 es ajustado; V2-V3 no
Gates y recortes ya definidos
¿Qué complicamos de más?
Seis fuentes pueden ser demasiado; IMERG y POWER se solapan en lluvia
Si hay retraso, quedarse con POWER + SMAP + SoilGrids
¿Valor para un agricultor real?
Plausible, no demostrado: no hay usuarios validados
Hablar con al menos una persona del sector antes de la entrega
¿Qué nos diferencia?
Honestidad sobre resolución e incertidumbre y comparación histórica
Que la demo lo muestre en los primeros 60 s
¿Qué impediría ganar?
Datos de 9 km presentados como de parcela; ningún usuario validado; demo frágil; no leer los criterios 2026
Reglas de interfaz de la sección 6; respaldo offline; revisar guías del 13 nov
11. Plan definitivo y recomendación ejecutiva
Elemento
Decisión
1. Nombre provisional
RotaSat
2. Propuesta de valor
Comparar rotaciones de cultivo contra 10 años de datos NASA, con razones, incertidumbre y las prioridades del agricultor
3. Usuario objetivo
Productor de temporal en una región piloto, y su asesor técnico
4. Problema específico
Decidir qué sembrar ante calor, lluvia variable y suelo descubierto, sin herramientas explicables ni datos accesibles
5. Solución principal
Aplicación web que dibuja el terreno, perfila su zona agroclimática y compara tres rotaciones
6. Diferenciador
Repetición histórica ("gana N de M años"), honestidad de resolución y estabilidad frente a prioridades
7. Stack
Vite + React + TypeScript, Tailwind/shadcn, MapLibre, ECharts, FastAPI, Parquet/JSON, despliegue estático + API
8. Datasets
POWER, IMERG, SMAP L4, MODIS NDVI, SoilGrids, FAO EcoCrop/FAO-56 (SRTM en V1-V2)
9. Algoritmo
Reglas duras + enumeración + scoring multicriterio + repetición histórica + sensibilidad
10. Arquitectura
Monolito modular: pipeline offline, API FastAPI, SPA, modo demo estático
11. V0
Mapa, perfil, rotación y prioridades, comparador de 3 rotaciones, explicación, fuentes
12. V1
Repetición histórica, NDVI, vulnerabilidad, sensibilidad, reporte, ES/EN, scrollytelling
13. V2 y V3
V2: HLS, pendiente, escenarios de sensibilidad, multi-terreno. V3: proyecciones, ECOSTRESS, calibración local
14. Equipo
TL, FE-A, FE-B, BE, DATA, SCI (sección 8)
16. Hitos críticos
G1 (H12) flujo con 1 celda real; G2 (H18) V0 desplegada; G3 (H32) congelación; G4 envío ≥ 2 h antes del cierre
17. Riesgos principales
Descargas NASA lentas; reglas sin respaldo de un agrónomo; integración tardía; no leer las guías 2026
18. Demostración
Historia ficticia etiquetada + flujo en vivo + respaldo offline
19. Premios prioritarios
Best Use of Science, Best Use of Data, Local Impact; secundarios Storytelling y Galactic Impact
15. Primeras tareas de cada integrante: TL → DEVOPS-001 y BE-001; FE-A → UX-001 y FE-001; FE-B → MAP-001; BE → BE-001 y BE-002; DATA → DATA-001, DATA-002, DATA-004; SCI → SCI-001, SCI-002, SCI-003.
20. Criterios objetivos para considerar el proyecto listo para competir
[ ] El flujo completo funciona en un dispositivo limpio en menos de 3 minutos
[ ] Tres rotaciones comparadas, una de ellas la actual del usuario
[ ] Cada cifra tiene fuente, clase de dato y resolución visibles
[ ] Ninguna afirmación de rendimiento, de precisión de parcela ni de beneficio porcentual
[ ] Pruebas de contrato, doradas y de flujo en verde
[ ] Revisión de un agrónomo documentada (o los supuestos etiquetados como tales)
[ ] Demo funcionando sin red, video grabado y repositorio público con README
[ ] Casilla de términos marcada y envío realizado antes del cierre
Si hoy empezáramos a desarrollar, estas serían las primeras 12 acciones concretas del equipo
El código no debe adelantarse hasta confirmar las reglas del evento (acción 1); las acciones 2 a 6 son preparación sin código y pueden hacerse antes del sábado.
1. TL: preguntar al Local Lead qué trabajo previo está permitido y a qué hora cierra el envío; anotar la respuesta en el README.
2. TL: leer la página completa del reto y las guías 2026 el 13 nov; actualizar la sección 1 de este documento.
3. DATA: crear cuentas Earthdata para los seis integrantes y verificar acceso a GES DISC, NSIDC y LP DAAC (DATA-002).
4. DATA: confirmar en cada catálogo resolución, latencia y licencia de las fuentes de la sección 2 (DATA-001).
5. SCI: redactar en papel el catálogo de 10-12 cultivos con requisitos y fuente (SCI-001) y contactar a un agrónomo para revisar las reglas.
6. TL + SCI: decidir la región piloto tras revisar SIAP y la disponibilidad de datos.
7. TL: crear el repositorio, CI y tablero con el backlog de la sección 8 (DEVOPS-001), dentro de lo que permitan las reglas.
8. BE + FE-A: congelar openapi.yaml y ejemplos JSON en las primeras 2 horas del evento (BE-001).
9. FE-A: levantar el scaffold con servidor mock y la guía visual (FE-001, UX-001).
10. DATA: lanzar a H0 la descarga de SMAP L4 para las celdas piloto y avisar a BE y SCI cuando la primera celda esté disponible (DATA-003, DATA-004).
11. SCI: implementar y probar los indicadores sobre series sintéticas mientras llegan los datos reales (SCI-003).
12. TL: desplegar la app vacía con mock a H8 (DEVOPS-002) y preparar la integración 1 para H10.
Fuentes consultadas
• NASA Space Apps: calendario y FAQ 2026
• Guía de envío de proyectos
• Judging & Awards Guide
• Premios globales 2025
• NASA SMD: registro 2026
• Internshala: fechas clave 2026
• NASA SMAP: productos de datos (el material que adjuntaste)
• NASA Acres: tillage, FutureFarmNow, RFD-TV
No pude abrir la página oficial del reto (el sitio bloquea la lectura automatizada). Las resoluciones de las fuentes de datos, salvo SMAP, vienen de mi conocimiento de los catálogos y están marcadas para verificación.