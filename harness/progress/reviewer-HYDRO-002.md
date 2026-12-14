# reviewer · HYDRO-002

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — Criterios HYDRO-002 (re-scope, sin exigir datos reales): (1) balance diario ΔV=directa+escorrentía-ET-I-Q por paso en simulate()/DailyFlux, cierre exacto asertado por test_simulation_balance_closure_and_bounds (approx 1e-9); (2) ET con precedencia et_mm→Penman-Monteith→Hargreaves→constante (penman_monteith_et_mm, hargreaves_et_mm, extraterrestrial_radiation_mj, tests de valores conocidos), Green-Ampt acumulativo (green_ampt_daily_increment_mm, punto fijo), SCS-CN (scs_runoff_mm, CN=80→13.80mm) y SoilParameters alineable a SoilGrids (from_fractions sand/clay, classify_texture, mezcla geométrica Ks, CN por HSG, overrides explícitos); (3) persistencia/activación (active, persistence_events, persistence_days_after) y calibrate_persistence determinista por rejilla (primer mínimo estricto, RMSE días) contra observaciones del llamador, con recuperación sintética 0.35 y 2-parámetros en tests; (4) monte_carlo_persistence con default_rng(seed), perturbación de infiltración/ET/precipitación (+CN opcional) y percentiles p10/p50/p90; (5) fixture sintética etiquetada en docstring del módulo, run_demo ("DEMO SINTÉTICA"/"ESTO NO ES VALIDACIÓN", test_demo_output_labelled_synthetic) y cabecera de docs/references/07-hidrologia.md ("SIN calibrar ni validar... sintético y no es validación"); (6) checklist honesto en 07-hidrologia.md §Limitaciones: SoilGrids, persistencia observada real, ET real, precipitación por depresión, geometrías reales, validación OOS e identificabilidad. Evidencia ejecutada en esta sesión (alcance acotado pedido, sin gate ni suite completa): OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_hydrology.py -q → 24 passed; uv run ruff check hydrology.py+test → All checks passed; uv run mypy --strict mal_data_climate/ml/hydrology.py → Success.
R-2: cumplido — tests/test_hydrology.py (24 tests) muerden el cambio: cierre de balance por paso, valores conocidos de Hargreaves/SCS-CN, propiedades Green-Ampt, precedencia ET, recuperación de calibración y determinismo MC; revertir hydrology.py rompe la colección/ejecución de la suite acotada.
R-3: cumplido — código autocontenido en mal_data_climate/ml/hydrology.py (solo stdlib+numpy), tests y doc propios; no descarga datos ni impone forcing, el llamador aporta precip/observaciones; ningún otro dueño de recurso tocado por esta feature.
R-4: cumplido — alcance HYDRO-002 limitado a 3 ficheros: mal_data_climate/ml/hydrology.py (1140 líneas), tests/test_hydrology.py (400), docs/references/07-hidrologia.md (217); el árbol tiene cambios ajenos de otras features en curso que no se atribuyen a HYDRO-002. Sin tocar nada en esta revisión.
R-5: cumplido — sin interfaces/ABCs anticipadas ni plugin points; funciones concretas y dataclasses con validación; calibrate_infiltration_multiplier es un atajo documentado sobre calibrate_persistence, no una abstracción especulativa.
R-6: cumplido — grep de /home/, /Users/, password/secret/api-key/PRIVATE en los 3 ficheros: SIN_COINCIDENCIAS.

## Bloqueantes
(ninguno para el re-scope HYDRO-002; la calibración/validación con datos reales sigue pendiente en HYDRO-001 y así está declarado en código y docs)

## No bloqueante
- No se ejecutó gate ni suite completa por instrucción expresa de alcance acotado; antes de marcar done el líder debe pasar la puerta completa de init.sh (GATE-1..4 las aplica harness finish).
- Residuos de naming: docstring del módulo, tests y doc/07 aún dicen HYDRO-001 (código heredado del intento anterior). No inducen a error sobre validación — el etiquetado sintético es correcto en los tres sitios — pero conviene renombrar la procedencia a HYDRO-002 en una limpieza posterior.
- μ.cert 0.85: certeza alta dentro del alcance acotado verificado (24 tests + ruff + mypy --strict + inspección de los 3 ficheros); el resto de la duda es el gate completo no ejecutado por diseño del encargo.
