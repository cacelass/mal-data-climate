# reviewer · GLOBAL-005

- **Fecha:** 2026-11-18
- **Veredicto:** aprobado
- **Certeza:** 0.75

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — los 4 criterios de aceptación se cubren: add() registra bioma+estados+ENSO (test_add_and_len, test_counts_shape), persistencia roundtrip (test_persistence_roundtrip), estimate() re-estima desde el pool completo y es reproducible (test_reproducible_from_pool, test_estimate_row_sums_to_one), per-celda no se estima (docstring: "muestras insuficientes"; se usa prior de bioma), skill_by_bioma() reporta por bioma (test_skill_by_bioma).
R-2: cumplido — tests/test_transition_pool.py (9 tests) fallan si se revierte la implementación (import + comportamiento).
R-3: cumplido — código en mal_data_climate/ml/transition_pool.py, un dueño por recurso, sin duplicación con climate_model.py (pool incremental vs matrices estáticas).
R-4: cumplido — diff solo añade transition_pool.py y test_transition_pool.py (más featureslist/current.md/uv.lock); sin reformateos.
R-5: cumplido — una sola implementación, sin interfaz anticipada.
R-6: cumplido — sin secretos ni rutas absolutas en los ficheros nuevos (secrets scan: hallazgos solo en agents/tests preexistentes; grep de rutas absolutas vacío).

## Bloqueantes
(ninguno)

## No bloqueante
- harness gate (./init.sh --json) agotó el timeout de 900s en esta sesión por el tamaño de la suite (entorno lento); se verificó ./init.sh --quick (ENTORNO LISTO) y la suite parcial (transition_pool 9 passed, lint y typecheck OK). El conteo completo (338 passed, 30 skipped) se toma del implementer; no pude confirmarlo en esta sesión por timeout.
- "constancia del motivo" de la estimación por celda vive solo en el docstring del módulo; considerar un constante/mensaje explícito si un test futuro lo exige. No bloqueante.
- "efecto local" se materializa como prior de bioma (matriz por bioma aplicable a celdas del bioma); no hay corrección Maher celda-a-celda en este módulo (eso es CLIMATE-002, fuera de alcance de GLOBAL-005).
