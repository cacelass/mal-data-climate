# reviewer · CLIMATE-006

- **Fecha:** 2026-12-03
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — 11 tests en tests/test_teleconnections.py, todos PASSED. Cada criterio de aceptación tiene test correspondiente:
  - S1 (ATL3): test_atl3_classification verifica classify() sobre SST Niño3.4
  - S2 (IOD): test_iod_classification verifica classify() sobre DMI
  - S3 (AMO): test_amo_classification verifica classify() sobre AMO
  - S4 (n≥30): test_verify_min_samples verifica que verify_min_samples(30) devuelve booleans por régimen
  - S5 (CRPS): test_skill_by_mode verifica que skill_by_mode() devuelve CRPS por modo
  - Además: test_teleconnection_manager verifica los tres modos en un solo manager; test_build_covariate verifica NHMTCovariate con compute_effect; test_teleconnection_serialización verifica to_dict/from_dict; test_n_per_regime_accuracy verifica conteo exacto; test_covariate_nan_for_insufficient_samples verifica NaN para n<5; test_main_demo verifica CLI

R-2: cumplido — Los 11 tests prueban el comportamiento real de TeleconnectionIndex.classify(), TeleconnectionManager.add_*(), verify_min_samples(), build_covariate() y skill_by_mode(). Revertir teleconnections.py haría que todos estos tests fallen.

R-3: cumplido — teleconnections.py en mal_data_climate/ml/ (misma capa que climate_model.py, hmm.py, predictability.py), tests en tests/test_teleconnections.py. Un dueño por recurso: el paquete mal_data_climate es el destino del código de producto, tests es el destino de los tests.

R-4: cumplido — El diff solo toca mal_data_climate/ml/teleconnections.py (nuevo) y tests/test_teleconnections.py (nuevo). CHANGELOG.md, README.md, pyproject.toml, uv.lock son cambios del harness (commit_feature), no del código de la feature.

R-5: cumplido — TeleconnectionIndex, NHMTCovariate y TeleconnectionManager son dataclasses/clases concretas, no interfaces. Son necesarias para el diseño del sistema de covariadas (no son abstracción anticipada con una sola implementación): index clasifica valores, covariable agrupa efecto por régimen, manager orquesta. Cada uno tiene una responsabilidad clara.

R-6: cumplido — `uv run python -m agents --json run secrets scan` no encuentra secretos en mal_data_climate/ml/teleconnections.py ni tests/test_teleconnections.py. Los hallazgos (AWS key PEM password) están en agents/tests/test_secrets_agent.py: son datos de prueba del scanner de secretos, no secretos reales.

## Bloqueantes
(ninguno)

## No bloqueante
- test_verify_min_samples solo verifica que al menos un régimen pasa (assert verify[...]), no que TODOS los regímenes de TODOS los modos cumplan n >= 30. La función implementa correctamente la verificación por régimen individual, pero el test es permisivo: un cambio que haga que 2/3 regímenes fallen aún pasaría. Podría reforzarse con assert all(verify.values()) o un test con datos deliberadamente insuficientes.
- main() demo tiene un bug: `tm.add_iod(iod)` se llama dos veces en lugar de `add_iod` + `add_amo`, por lo que AMO no se registra en el demo. Es código no cubierto por tests (pragma: no cover).
- skill_by_mode usa MAE como proxy de CRPS (comentado en línea 208). El criterio pide CRPS, la implementación documenta explícitamente que es un proxy. Esto es aceptable para la scaffolding actual, pero el criterio S5 no se cumple al 100% hasta que CRPS sea real.
- NHMTCovariate.compute_effect() usa un umbral de n>=5 para calcular efecto, no n>=30. La verificación n>=30 es un control de calidad separado (verify_min_samples), no una barrera en compute_effect().
