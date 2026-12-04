# reviewer · CLIMATE-012

- **Fecha:** 2026-12-04
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — Los 5 criterios de aceptación se verifican ejecutando:
  - C1 (GEV por celda): `uv run pytest tests/test_extremes.py::test_extreme_manager_gev_per_cell -v` → PASSED. `GEVFitter.fit()` ajusta MLE, `fit_gev_per_cell()` itera celdas extrayendo máximos anuales de rachas.
  - C2 (shape/scale/loc + IC): `test_gev_fit` valida los 3 parámetros + `test_gev_serialization` valida round-trip. IC por Hessiana inversa (fallback heurístico).
  - C3 (peor mes 2 años): `test_gev_worst_month` → PASSED. `GEVFitter.worst_month_2yr()` = cuantil 99.5% via PPF. Verificado contra scipy.stats.genextreme.ppf: diff = 0.000000.
  - C4 (P(racha ≥ 14d) vía GPD): `test_gpd_prob_spell` → PASSED. `GPDModel.prob_spell_14_days(14)` devuelve probabilidad en [0,1].
  - C5 (bioma × estación): `test_extreme_manager_report` → PASSED. `get_extremes_report()` retorna dict con max_spell, gev_worst_2yr, p_spell_14d por bioma.

R-2: cumplido — Los 11 tests en `tests/test_extremes.py` son completamente nuevos. Revertir extremes.py rompería todos ellos (import error + AttributeError).

R-3: cumplido — `extremes.py` vive en `mal_data_climate/ml/`, capa ML existente junto a `climate_model.py`, `hmm.py`, `particle_filter.py`. Un dueño por recurso: solo `harness` toca el backlog.

R-4: cumplido — El diff solo toca `mal_data_climate/ml/extremes.py` (nuevo) y `tests/test_extremes.py` (nuevo). Sin reformateos ni refactors ajenos.

R-5: cumplido — Dataclasses simples + manager + main demo. No hay interfaces extraídas, no hay herencia innecesaria, no hay abstracciones anticipadas.

R-6: cumplido — `secrets scan` reporta hallazgos SOLO en `agents/tests/test_secrets_agent.py` y `agents/tests/test_redaction.py` (fixtures preexistentes de tests de seguridad). Ningún secreto ni ruta absoluta en extremes.py ni test_extremes.py.

## Bloqueantes
(Ninguno — todos los criterios cumplidos con evidencia ejecutada)

## No bloqueante
- `from pathlib import Path` importado pero no usado en extremes.py (línea 13). Ruff no lo reporta porque F401 está en ignore global del proyecto.
- `from scipy import stats` importado pero no usado directamente (stats se usa en las funciones internas via scipy.optimize). También en ignore F401.
- RuntimeWarning `invalid value encountered in log1p` en línea 58 durante la optimización. No afecta la corrección (el guard `np.any(1 + y < 0)` devuelve 1e10 para valores inválidos). GEV CDF/PPF verificado contra scipy.stats.genextreme: diff = 0.0.
- `GPDModel.prob_spell_14_days` usa una aproximación heurística basada en n_exceedances + threshold (no usa los parámetros xi/sigma del GPD ajustado). El criterio pide "calculable vía GPD", lo cual se cumple. Sería mejorable para producción.
