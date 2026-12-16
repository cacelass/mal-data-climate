# Product Requirements Document

> Documento **generado** (`documentation update_prd`) desde el estado del proyecto: `references/00-objetivo.md`, `harness/featureslist.json` y `features/*.feature`. No lo edites a mano — se sobrescribe. Actualizado: 2026-12-16

## Objetivo

# 00 — Objetivo del proyecto (contrato SCOPE-001)

> Este documento es el **contrato** de `mal-data-climate`. Define qué pregunta
> responde el proyecto, cómo se mide que la respuesta es buena (con umbral
> numérico), con qué datos se cuenta y cuándo se da por terminado o se
> replantea. Todas las features posteriores se deciden contra este contrato.
>
> Fuente: `resumen_llm.md` (investigación 2026-10-17), §1, §11 y §12.1-A3.

---

## 1. Pregunta a responder

**¿Qué probabilidad de activación (agua ≥ 7–14 días) tiene cada depresión del
DEM, mes a mes, en cada trayectoria Monte Carlo de 24 meses?**

La cadena completa es: clima → zonas de acumulación de agua (charcas) →
hábitat de cría de *Anopheles* → riesgo de malaria. Este proyecto cubre el
tramo **clima → activación de depresiones**. Complementa al ABM del Centinela:
el ABM simula transmisión; esta capa climática **anticipa el forzamiento**.

El insight de diseño clave: las ubicaciones de charcas son ~**estáticas** (las
depresiones del DEM no cambian en 2 años); lo **dinámico** es la *frecuencia de
activación* de esas depresiones. El producto no es "dónde habrá charcas" (eso
es el inventario de depresiones, se calcula una vez), sino la probabilidad de
que cada depresión se active con agua persistente mes a mes.

### Horizonte: 24 meses (2 años)

No se predice el tiempo de mañana — se proyecta la **evolución del riesgo de
hábitat de cría** a escala interanual. A 24 meses el NWP (pronóstico numérico,
skill hasta ~2 semanas) **no entra**; la herramienta adecuada es cadenas de
Markov estacionales condicionadas a ENSO + Monte Carlo, más una corrección de
tendencia que es quien carga la no estacionariedad.

### Qué NO es este proyecto

- **No predice casos de malaria** — de hábitat a incidencia van los factores
  humanos (intervenciones, resistencia, movilidad, inmunidad) que modela el
  ABM con sus propios escenarios. Decir "en 2 años habrá X% más malaria" con
  solo clima sería overclaiming.
- **No hace NWP de corto plazo** — no compite con ECMWF/Open-Meteo a plazos
  de días-semanas.
- **No predice charcas sub-píxel** — a 30 m ningún DEM ve charcas métricas;
  se modela *activación de depresiones*, no charca observada.

## 2. Métrica de éxito (con umbral)

**Métrica:** CRPS (Continuous Ranked Probability Score) de las trayectorias
Monte Carlo vs **climatología mensual + tendencia lineal** como baseline.

**Skill:**

```
S = 1 − CRPS_modelo / CRPS_climatology
```

**Gate pre-registrado** (`resumen_llm.md` §12.1-A3 — declarado ANTES de mirar
resultados; se mide con hindcast walk-forward sobre CHIRPS diario 1981–2024 +
ONI/Niño3.4, split temporal estricto train ≤ Y−1 / test = Y, y se reporta **por
estación × bioma**, no solo en promedio):

| S (ENSO + tendencia) | Interpretación | Acción |
|---|---|---|
| **S < 0.05** | Techo casi nulo a esta escala | Replantear alcance (¿solo picos estacionales?) o abandonar la predicción de años |
| **0.05 ≤ S < 0.12** | Techo modesto — proyecto "útil pero no espectacular" | Seguir con expectativas bajadas; priorizar A1/A2 y no pulir de más |
| **0.12 ≤ S < 0.30** | Techo sano | Construir el sistema completo con gates |
| **S ≥ 0.30** | Techo alto (señal fuerte) | Priors: priorizar rapidez sobre perfección |

El número S resultante queda escrito en `docs/` **antes** del primer commit
del prototipo (resultado obligatorio del estudio de techo, feature CLIMATE-003).

## 3. Datos de partida

| Dato | Qué aporta | Estado |
|---|---|---|
| CHIRPS diario 0,05° (~5 km), 1981–presente | Lluvia histórico → estados bins, días húmedos, rachas | ✅ ya integrado en el manifest (`chirps_rainfall_daily`) |
| ONI / ENSO Niño3.4 (ERSSTv5) | Motor de variabilidad interanual; condicionamiento de matrices | Fuente externa, integración pendiente |
| ERA5 / ERA5-Land 0,1°–0,25° | tmean, humidity → ETo FAO-56; soil water | ✅ ya integrado (`era5_temp`, etc.) |
| DEM 30 m (Copernicus GLO-30 primario, NASADEM fallback en bosque, MERIT para hidrología) | Inventario estático de depresiones + TWI | Parcial (MERIT en repo; GLO-30/NASADEM vía OpenTopography/CDSE) |
| JRC GSW Yearly/Monthly History 30 m | Proxy estacional de agua para calibrar activación | ✅ loader `jrc_gsw`; export GEE pendiente |
| SoilGrids 250 m | Infiltración por depresión (balance hídrico) | ❌ loader nuevo pendiente |
| SMAP soil moisture 9 km | Validación satélite de la señal de humedad | ❌ loader nuevo pendiente (el `smap` actual es salinidad oceánica) |

Contrato de datos: `data/<aoi>/manifest.json` (schema v3.1, spec
`docs/specs/data/spec.md`) — única fuente de verdad; nada se hardcodea.

## 4. Criterio de parada

1. **El estudio de techo de predecibilidad (CLIMATE-003) se completa ANTES de
   invertir en el pipeline completo.** Coste: 1–2 días de hindcast walk-forward
   sobre datos ya disponibles. El número S se escribe en `docs/` antes del
   primer commit del prototipo.
2. **Si S < 0.05 → el proyecto se replantea.** Techo casi nulo: o se acota el
   alcance (p. ej. solo picos estacionales, sin proyección de 2 años) o se
   abandona la predicción interanual. No se construye el sistema completo para
   descubrir después que no hay señal.
3. Cada componente posterior (matrices Markov×ENSO, MC, traducción a charcas)
   se gatea contra climatología con ΔCRPS/ΔBrier pre-registrado OOS; un bioma
   que falla su gate degrada a "climatología únicamente" en el mapa (el mapa
   nunca miente).

## 5. Usuarios y producto

- **Usuario:** programa de eliminación de malaria (Ghana, primera AOI) —
  planificación estacional e interanual de intervenciones (larvicidas,
  equipos), no alertas de corto plazo.
- **Producto:** probabilidad de activación por depresión × mes × miembro MC
  (`activation_pred`), agregada a mapa de hábitat con escenario modal + bandas
  P10–P90, como capa de entrada del SDSS/ABM. Interfaz de entrega:
  `forcing_interannual` (Parquet por AOI) según el contrato de `resumen_llm.md`
  §11.3.
- **Productos accionables ya** (sin esperar a los 2 años): índice de prioridad
  de depresiones (hotspots para larvicida), escenarios what-if de
  calentamiento, "peor mes de los próximos 2 años" (GEV/GPD).

## 6. Alcance y riesgos

**En alcance:** motor climático (NHMM/Markov×ENSO + tendencia + MC con
años-analog), contrato `forcing_interannual`, traducción físico-estadística a
activación de depresiones, gates de skill por bioma, filtro de partículas
mensual.

**Fuera de alcance:** incidencia de malaria (ABM), NWP corto plazo, charcas
sub-píxel, resolución sub-5 km.

**Riesgos principales:**

| Riesgo | Mitigación |
|---|---|
| Señal ENSO débil/estación-dependiente en Ghana (África Occidental) | Es exactamente lo que mide CLIMATE-003 antes de invertir |
| Matrices celda×mes×ENSO inviables (~7–14 muestras) | Pooling jerárquico por bioma + efectos celda Maher (CLIMATE-002) |
| MC celda-a-celda → mapas incoherentes e incertidumbre subestimada | Años-analog completos (CLIMATE-001) |
| No estacionariedad (cambio climático) | Corrección de tendencia (evolutivo) como pieza explícita del modelo |
| Resolución de los datos (5–9 km) limita la predicción a 30 m | Techo de ejecución declarado: modelar activación de depresiones, no charcas observadas |

## 7. Referencias

- **Kelly et al. 2012** — SDSS framework para eliminación de malaria (paper de
  referencia del Centinela): `papers/spatial-analysis/MalariaEliminationWithSpatialDecisionSupportSystems.md`
  (repo raíz). Este proyecto es la capa climática del SDSS.
- Investigación interna: `resumen_llm.md` §1 (horizonte e idea central),
  §9 (modelos transferidos de edgebet: gate pre-registrado, walk-forward
  anti-leakage, baseline fuerte), §11 (contrato de interfaz 24 meses),
  §12.1-A3 (gate de techo de predecibilidad), §13 (NHMM/MARX, familias
  candidatas).
- Corpus de conocimiento: `docs/knowledge/references/` (se amplía en
  RESEARCH-001).

## Alcance

**Backlog:** 5 blocked · 69 done

| Feature | Estado | Título |
|---------|--------|--------|
| SCOPE-001 | done | Definir qué se quiere resolver |
| RESEARCH-001 | done | Qué se sabe ya sobre este problema |
| EDA-001 | done | Exploración inicial en los notebooks |
| DATA-001 | done | EDA del dataset principal |
| FEAT-001 | done | Pipeline de features reproducible |
| MODEL-001 | done | Baseline entrenado y evaluado |
| QA-001 | done | Batería de calidad en verde |
| KNOW-001 | done | Corpus de conocimiento al día |
| CLIMATE-001 | done | Coherencia espacial en el Monte Carlo (años-analog) |
| CLIMATE-002 | done | Pooling jerárquico de matrices de transición por bioma |
| CLIMATE-003 | done | Estudio de techo de predecibilidad (1-2 días) |
| CLIMATE-004 | done | HMM con estados latentes (monzón activo/break) |
| CLIMATE-005 | done | Markov de orden 2 para captura de rachas |
| CLIMATE-006 | done | Incorporar modos de teleconexión (ATL3, IOD, AMO) |
| CLIMATE-007 | done | Híbrido estadístico-dinámico con SEAS5 para el año 1 |
| CLIMATE-008 | done | Filtro de partículas: pronóstico auto-correctivo mensual |
| CLIMATE-009 | done | Degradación elegante por bioma con kill switch |
| CLIMATE-010 | done | Índice de prioridad de depresiones |
| CLIMATE-011 | done | Escenarios what-if de calentamiento |
| CLIMATE-012 | done | GEV en máximos de racha húmeda |
| GLOBAL-001 | done | Región como entidad de primer clase: catálogo versionado + geometría |
| GLOBAL-002 | done | Lectura por ventana sobre COG remoto, sin materializar |
| GLOBAL-003 | done | Paquete de region: build / inspect / status desde un spec declarativo |
| GLOBAL-004 | done | Bucle de exploracion por punto: semilla, pull, piso, evalua, expande |
| GLOBAL-005 | done | Pool incremental de la matriz de transicion por bioma |
| GLOBAL-006 | done | Depresiones a 30 m dentro de la ventana, no DEM agregado a 0,05 grados |
| GLOBAL-007 | done | Estrategia de coste de la serie diaria (peticiones, no bytes) |
| GLOBAL-008 | done | Presupuesto de almacenamiento: Parquet, cache con tope y estado empaquetado en bits |
| GLOBAL-009 | done | El producto conserva la dimension de miembro (ano-analog) para no perder coherencia espacial |
| GLOBAL-010 | done | Techo de ejecucion medido: cuantos GB y horas cuesta un pais |
| GLOBAL-011 | done | Descarga por frente epidemico: los nodos cerrados no se piden |
| BM-001 | done | Frontera Python <-> C++ del simulador BM |
| BM-002 | done | Visualizacion incremental: el BM emite frames mientras simula |
| BM-003 | done | Formalizacion del BM para publicacion |
| PROC-001 | done | Flujo de rama y PR para el trabajo externo |
| DATA-010 | done | Spike OLMoEarth v1.3 como proveedor unico de embeddings estaticos |
| STAKE-001 | blocked | Validacion externa con ONGs y asociaciones de malaria |
| BM-004 | done | Verificar y documentar el contrato real del ABM existente |
| INT-001 | done | Mapa del contrato de integracion con mal-core y mal-commonlib |
| INT-002 | done | CHIRPS diario: leer el COG por ventana en vez del tif.gz completo |
| GLOBAL-012 | done | Piloto con 2-3 zonas y presupuesto de disco explicito |
| GLOBAL-013 | done | Tope duro de 10 GB y data/ fuera de git |
| HAB-001 | done | El ABM pregunta si en un nodo se forma charco; respondemos con evidencia |
| HAB-002 | done | Adaptar En-Peu a charcas: lamina de agua en depresiones, no inundacion urbana |
| NB-001 | done | Notebooks del sistema completo, solo cuando la infraestructura este cerrada |
| CLIMATE-013 | done | Modelo hibrido: XGBoost + matriz 3x3 por bioma x ENSO con validacion espacial |
| HYDRO-001 | blocked | Calibración hidrológica: balance hídrico ΔW = P - ET - I - Q con SoilGrids y ET |
| PIPE-001 | done | Unificación del pipeline principal: deprecando main.py genérico |
| PACK-001 | done | Empaquetado correcto: setuptools find_packages y wheel verificable |
| VAL-001 | blocked | Hindcast real 2000-2024: walk-forward validation con métricas reales |
| RES-001 | done | Resolución espacial honesta: variables topográficas derivadas vs DEM raw |
| CAT-001 | done | Catálogo único de datasets: config/datasets.yaml + validador contratos |
| INT-003 | done | Contrato forcing_interannual.parquet v1.0 para MalariaSentinel/mal-core |
| ENS-001 | done | Predicciones 24m con incertidumbre ENSO: escenarios + propagación |
| VAL-002 | done | Pipeline hindcast walk-forward ejecutable con fixture sintética etiquetada |
| HYDRO-002 | done | Modelo hidrológico ejecutable listo para calibrar con datos reales |
| DATA-011 | done | Materializar los ficheros del manifest de datos con sha256 verificado |
| INT-004 | done | Alineación en vivo del contrato forcing_interannual con mal-core |
| CLIMATE-014 | blocked | Sam Niño atlántico dividido EANI/CANI y barrera primaveral en el condicionamiento |
| CLIMATE-015 | blocked | Miembro SEAS5-BCSD (0-6 meses) fusionado con Markov×ENSO por bioma |
| CLIMATE-016 | done | Corrección de sesgo QM por bioma×mes de la activación antes que asimilación |
| OBS-001 | done | Capa de observación Sentinel-1 por depresión con desacuerdo entre proxies |
| EMB-001 | done | Piloto embeddings fundacionales con lectura real, stats-pooling y split espacial |
| KNOW-002 | done | Refresh de topics de dominio del corpus y fuentes fundacionales superadas |
| VAL-003 | done | Hindcast real ejecutado y reportado: degradación a climatología si S<0.05 |
| INT-005 | done | Verificación documental de alineación con mal-core: ausencia, diff y propuesta |
| CLIMATE-017 | done | Pipeline SEAS5-BCSD + fusión por bioma con sonda WDCC (fixture etiquetada) |
| CLIMATE-018 | done | Validación EANI/CANI contra EOF y SST reales con decisión de gate |
| HYDRO-003 | done | Calibración hidrológica contra proxy mensual GSW con suelo y ET0 reales |
| HYDRO-004 | done | Forcing ET0 diario real desde NASA POWER (sin credenciales) para el balance hídrico |
| CLIMATE-019 | done | Gradiente atlántico invernal y asimetría ENSO contra el incumbente ATL3+ONI |
| CLIMATE-020 | done | Sabor ENSO EP/CP e interacción con el Atlántico Niño en la lluvia de Ghana |
| DATA-012 | done | CHIRPS v3 en Ghana: loader por ventana, comparación v2-v3 y re-ejecución del incumbente |
| VAL-004 | done | Hindcast con split literal 2000-2018/2019-2024 sobre CHIRPS+ENSO reales completos |

## Contratos de aceptación (Gherkin)

- `BM-001.feature` — Frontera Python <-> C++ del simulador BM
- `BM-002.feature` — Visualizacion incremental: el BM emite frames mientras simula
- `BM-003.feature` — Formalizacion del BM para publicacion
- `CAT-001.feature` — Catálogo único de datasets: config/datasets.yaml + validador contratos
- `CLIMATE-002.feature` — Pooling jerárquico de matrices de transición por bioma
- `CLIMATE-004.feature` — HMM con estados latentes (monzón activo/break)
- `CLIMATE-005.feature` — Markov de orden 2 para captura de rachas
- `CLIMATE-006.feature` — Incorporar modos de teleconexión (ATL3, IOD, AMO)
- `CLIMATE-007.feature` — Híbrido estadístico-dinámico con SEAS5 para el año 1
- `CLIMATE-008.feature` — Filtro de partículas: pronóstico auto-correctivo mensual
- `CLIMATE-009.feature` — Degradación elegante por bioma con kill switch
- `CLIMATE-010.feature` — Índice de prioridad de depresiones
- `CLIMATE-011.feature` — Escenarios what-if de calentamiento
- `CLIMATE-012.feature` — GEV en máximos de racha húmeda
- `CLIMATE-016.feature` — Corrección de sesgo QM por bioma×mes de la activación antes que asimilación
- `CLIMATE-017.feature` — Pipeline SEAS5-BCSD + fusión por bioma con sonda WDCC (fixture etiquetada)
- `CLIMATE-018.feature` — Validación EANI/CANI contra EOF y SST reales con decisión de gate
- `CLIMATE-019.feature` — Gradiente atlántico invernal y asimetría ENSO contra el incumbente ATL3+ONI
- `CLIMATE-020.feature` — Sabor ENSO EP/CP e interacción con el Atlántico Niño en la lluvia de Ghana
- `DATA-010.feature` — Spike OLMoEarth v1.3 como proveedor unico de embeddings estaticos
- `DATA-011.feature` — Materializar los ficheros del manifest de datos con sha256 verificado
- `DATA-012.feature` — CHIRPS v3 en Ghana: loader por ventana, comparación v2-v3 y re-ejecución del incumbente
- `EMB-001.feature` — Piloto embeddings fundacionales con lectura real, stats-pooling y split espacial
- `ENS-001.feature` — Predicciones 24m con incertidumbre ENSO: escenarios + propagación
- `GLOBAL-004.feature` — Bucle de exploracion por punto: semilla, pull, piso, evalua, expande
- `GLOBAL-005.feature` — Pool incremental de la matriz de transicion por bioma
- `GLOBAL-007.feature` — Estrategia de coste de la serie diaria (peticiones, no bytes)
- `GLOBAL-010.feature` — Techo de ejecucion medido: cuantos GB y horas cuesta un pais
- `GLOBAL-011.feature` — Descarga por frente epidemico: los nodos cerrados no se piden
- `GLOBAL-012.feature` — Piloto con 2-3 zonas y presupuesto de disco explicito
- `HAB-001.feature` — El ABM pregunta si en un nodo se forma charco; respondemos con evidencia
- `HAB-002.feature` — Adaptar En-Peu a charcas: lamina de agua en depresiones, no inundacion urbana
- `HYDRO-002.feature` — Modelo hidrológico ejecutable listo para calibrar con datos reales
- `HYDRO-003.feature` — Calibración hidrológica contra proxy mensual GSW con suelo y ET0 reales
- `HYDRO-004.feature` — Forcing ET0 diario real desde NASA POWER (sin credenciales) para el balance hídrico
- `INT-002.feature` — CHIRPS diario: leer el COG por ventana en vez del tif.gz completo
- `INT-003.feature` — Contrato forcing_interannual.parquet v1.0 para MalariaSentinel/mal-core
- `INT-004.feature` — Alineación en vivo del contrato forcing_interannual con mal-core
- `INT-005.feature` — Verificación documental de alineación con mal-core: ausencia, diff y propuesta
- `KNOW-001.feature` — Corpus de conocimiento al día
- `KNOW-002.feature` — Refresh de topics de dominio del corpus y fuentes fundacionales superadas
- `MODEL-001.feature` — Baseline entrenado y evaluado
- `NB-001.feature` — Notebooks del sistema completo, solo cuando la infraestructura este cerrada
- `OBS-001.feature` — Capa de observación Sentinel-1 por depresión con desacuerdo entre proxies
- `PACK-001.feature` — Empaquetado correcto: setuptools find_packages y wheel verificable
- `PIPE-001.feature` — Unificación del pipeline principal: deprecando main.py genérico
- `PROC-001.feature` — Flujo de rama y PR para el trabajo externo
- `QA-001.feature` — Batería de calidad en verde
- `RES-001.feature` — Resolución espacial honesta: variables topográficas derivadas vs DEM raw
- `VAL-002.feature` — Pipeline hindcast walk-forward ejecutable con fixture sintética etiquetada
- `VAL-003.feature` — Hindcast real ejecutado y reportado: degradación a climatología si S<0.05
- `VAL-004.feature` — Hindcast con split literal 2000-2018/2019-2024 sobre CHIRPS+ENSO reales completos

