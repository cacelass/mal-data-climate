# Changelog

Todos los cambios relevantes del proyecto se documentan aquí.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es/1.0.0/).

---

## [Unreleased] — 2026-12-14

### Añadido

- feat(bm): Python-C++ frontier contract with deterministic stub engine (BM-001)

## [Unreleased] — 2026-12-07

### Añadido

- feat(chirps): COG windowed reader with cache and byte accounting (INT-002)

## [Unreleased] — 2026-12-07

### Añadido

- feat(cost): daily data cost strategy with pentadal fallback and year sampling (GLOBAL-007)

## [Unreleased] — 2026-12-06

### Añadido

- feat(epidemic): frontier-based downloading with closed-node filtering (GLOBAL-011)

## [Unreleased] — 2026-12-06

### Añadido

- feat(exploration): point-based exploration loop with budget and persistence (GLOBAL-004)

## [Unreleased] — 2026-12-06

### Añadido

- feat(scenarios): what-if warming and ENSO doubled frequency scenarios (CLIMATE-011)

## [Unreleased] — 2026-12-05

### Añadido

- feat(hybrid): SEAS5 statistical-dynamic hybrid with Markov-ENSO fusion (CLIMATE-007)

## [Unreleased] — 2026-12-05

### Añadido

- fix(notebooks): rutas relativas en vez de absolutas (NB-001)

## [Unreleased] — 2026-12-05

### Añadido

- feat(notebooks): complete system notebooks with data, puddles, ABM loop (NB-001)

## [Unreleased] — 2026-12-04

### Añadido

- feat(cost): cost tracking with budget enforcement for AOI datasets (GLOBAL-010)

## [Unreleased] — 2026-12-04

### Añadido

- feat(extremes): GEV/GPD for wet spell maxima with worst-month forecasting (CLIMATE-012)

## [Unreleased] — 2026-12-03

### Añadido

- feat(skill): biome CRPS gate with kill switch for degraded zones (CLIMATE-009)

## [Unreleased] — 2026-12-03

### Añadido

- feat(teleconn): ATL3/IOD/AMO teleconnection modes as NHMM covariates (CLIMATE-006)

## [Unreleased] — 2026-12-03

### Añadido

- feat(habitat): puddle formation query contract (HAB-001)

## [Unreleased] — 2026-12-03

### Añadido

- feat(particle): monthly re-weighting particle filter (CLIMATE-008)

## [Unreleased] — 2026-12-03

### Añadido

- feat(habitat): puddle formation query contract with depression traceability (HAB-001)

## [Unreleased] — 2026-12-03

### Añadido

- feat(particle): monthly re-weighting particle filter for forecasts (CLIMATE-008)

## [Unreleased] — 2026-12-03

### Añadido

- feat(particle): monthly re-weighting particle filter for forecasts (CLIMATE-008)

## [Unreleased] — 2026-12-03

### Añadido

- feat(hmm): hidden Markov model with latent states for monsoon cycles (CLIMATE-004)

## [Unreleased] — 2026-12-03

### Añadido

- feat(markov2): order-2 Markov chain for wet/dry spell capture (CLIMATE-005)

## [Unreleased] — 2026-12-03

### Añadido

- feat(pooling): hierarchical Maher pooling for transition matrices (CLIMATE-002)

## [Unreleased] — 2026-12-03

### Añadido

- feat(pooling): hierarchical Maher pooling for transition matrices (CLIMATE-002)

## [Unreleased] — 2026-11-18

### Añadido

- docs(bm): formalization for publication (BM-003)

## [Unreleased] — 2026-11-18

### Añadido

- feat(pool): incremental transition matrix pool by biome (GLOBAL-005)

## [Unreleased] — 2026-11-18

### Añadido

- feat(priority): depression priority index (CLIMATE-010)

## [Unreleased] — 2026-11-18

### Añadido

- feat(models): trainable baseline with metrics (MODEL-001)

## [Unreleased] — 2026-11-18

### Añadido

- docs(pr): branch and PR workflow policy (PROC-001)

## [Unreleased] — 2026-11-17

### Añadido

- feat(quality): lint, typecheck and test gate green (QA-001)

## [Unreleased] — 2026-11-17

### Añadido

- feat(features): reproducible per-cell feature table (FEAT-001)

## [Unreleased] — 2026-10-30

### Añadido

- feat(integration): contract map for mal-core/mal-commonlib (INT-001)

## [Unreleased] — 2026-10-30

### Añadido

- contrato ABM: flags, manifest, salida COG+sidecar, pitfall binario obsoleto (BM-004)

## [Unreleased] — 2026-10-30

### Añadido

- EDA reproducible: perfilado, fugas, informes markdown (DATA-001)

## [Unreleased] — 2026-10-29

### Añadido

- deteccion de depresiones a 30m: fill/TWI/curvatura + agregacion por atributo (GLOBAL-006)

## [Unreleased] — 2026-10-29

### Añadido

- paquete de region: build/inspect/status desde spec (GLOBAL-003)

## [Unreleased] — 2026-10-29

### Añadido

- techo de predecibilidad: hindcast walk-forward con 4 baselines (CLIMATE-003)

## [Unreleased] — 2026-10-29

### Añadido

- modelo hibrido: matriz transicion + LightGBM + CV espacial (CLIMATE-013)

## [Unreleased] — 2026-10-25

### Añadido

- producto forcing_interannual con dimension de miembro (GLOBAL-009)

## [Unreleased] — 2026-10-25

### Añadido

- tope duro de 10 GB en toda descarga y data/ fuera de git (GLOBAL-013)

## [Unreleased] — 2026-10-25

### Añadido

- Monte Carlo con anos-analog completos: la varianza regional deja de cancelarse (CLIMATE-001)

## [Unreleased] — 2026-10-24

### Añadido

- storage: Parquet+ZSTD, cache LRU, bits pack, no-materialize por defecto, --materialize explicito (GLOBAL-008)

## [Unreleased] — 2026-10-24

### Añadido

- diseno hibrido ML + matriz 3x3: XGBoost, 4 biomas, 3 estados, validacion espacial, purga de datos temporales (CLIMATE-013)

## [Unreleased] — 2026-10-23

### Añadido

- charcos como interfaz: tope de 10 GB, contrato de habitat para el ABM y adaptacion de En-Peu (HAB-001)

## [Unreleased] — 2026-10-23

### Añadido

- integracion real con mal-core: ABM existente, contrato de loaders y CHIRPS por COG (INT-001)

## [Unreleased] — 2026-10-23

### Añadido

- tickets del BM en C++, techo de ejecucion, frente epidemico y areas futuras (GLOBAL-010)

## [Unreleased] — 2026-10-23

### Añadido

- lectura por ventana sobre COG remoto sin materializar (GLOBAL-002)

## [Unreleased] — 2026-10-23

### Añadido

- catalogo de regiones versionado y recorte por poligono (GLOBAL-001)

## [Unreleased] — 2026-10-22

### Añadido

- plan de almacenamiento: Parquet, cache con tope y estado en bits (GLOBAL-008..009) (GLOBAL-008)

## [Unreleased] — 2026-10-22

### Añadido

- descarga real de datos, notebooks ejecutados y hallazgos con respuesta a SCOPE-001 (EDA-001)

## [0.1.0] — yyyy-mm-dd

### Añadido

- Proyecto generado con **[dskit](https://github.com/cacelass/dskit)** v1.16.0.
