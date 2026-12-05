# reviewer · CLIMATE-011

- **Fecha:** 2026-12-06
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — 4/4 criterios de aceptación verificados con evidencia ejecutada:
  - C1 (gancho implementado): `ScenarioHook.apply()` modifica params; `WarmingScenario` sum `temp_anomaly` a `temp_offset`; `ENSODoubledScenario` multiplica `enso_freq_mult`. Demostrado por `test_warming_scenario_applies` y `test_ensodoubled_scenario_applies`.
  - C2 (+0.5°C trayectorias MC): `test_scenario_manager_simulate` verifica forma (50,12) y `np.all(np.isfinite(trajectories))`. `main --demo` produce mean_end=1.43 coherente.
  - C3 (Niño doble frecuencia): `ENSODoubledScenario` con enso_multiplier=2.0 → enso_freq_mult=2.0. `test_ensodoubled_scenario_applies` + demo con mean_end=-0.58.
  - C4 (comparativa): `compare_scenarios` + `get_summary` devuelven JSON con trayectorias, estadísticas (mean, p95, p05, mean_end, end_p95) y comparativa. Demostrado por `test_scenario_manager_compare`, `test_scenario_manager_summary` y `main --demo` (3 escenarios comparados).

R-2: cumplido — `test_scenario_result_mean_end_increases_with_warming` verifica que +1.0C > +0.5C en mean_end (1.97 vs 1.43). Si se revierte `WarmingScenario.apply()`, este test falla.

R-3: cumplido — `mal_data_climate/ml/scenarios.py` en la capa ml (consistente con otros módulos ml: `climate_model.py`, `hmm.py`, `predictability.py`). Tests en `tests/test_scenarios.py`. Un dueño por recurso.

R-4: cumplido — diff solo toca `mal_data_climate/ml/scenarios.py` (nuevo) y `tests/test_scenarios.py` (nuevo). Sin reformateos ni cambios adyacentes.

R-5: cumplido — `ScenarioHook` como base con `WarmingScenario` y `ENSODoubledScenario` como dos implementaciones concretas. La abstracción es justificado por tener dos tipos de escenarios diferentes con lógica de apply distinta. No hay interfaces innecesarias.

R-6: cumplido — `uv run python -m agents --json run secrets scan` solo reporta hallazgos preexistentes en `agents/tests/test_secrets_agent.py` y `agents/tests/test_redaction.py` (test fixtures del scanner), no en los ficheros de CLIMATE-011. Sin secretos ni rutas absolutas en el diff.

## Bloqueantes
(ninguno)

## No bloqueante
- Cobertura de `scenarios.py`: 97% (103 stmts, 3 missing: líneas 155, 217-218 — el camino else de `main()` sin --demo y el `__main__` pragma).
- El hook de escenario es un módulo autónomo; la integración con `climate_model.py` para aplicar params reales no está hecha, pero los criterios de aceptación no lo requieren explícitamente.
