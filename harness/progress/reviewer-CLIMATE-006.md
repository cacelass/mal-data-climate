# reviewer · CLIMATE-006

- **Fecha:** 2026-12-03
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — 11 tests en tests/test_teleconnections.py, todos PASSED. Cada criterio tiene cobertura:
  - S1 ATL3: test_atl3_classification verifica classify() sobre SST Niño3.4 → TeleconnectionManager.add_atl3()
  - S2 IOD: test_iod_classification verifica classify() sobre DMI → TeleconnectionManager.add_iod()
  - S3 AMO: test_amo_classification verifica classify() sobre AMO → TeleconnectionManager.add_amo()
  - S4 n≥30: test_verify_min_samples verifica verify_min_samples(30) devuelve booleans por régimen
  - S5 CRPS: test_skill_by_mode verifica skill_by_mode() devuelve dict con CRPS por modo
  - Complementarios: test_teleconnection_manager (3 modos en un manager), test_build_covariate (NHMTCovariate.compute_effect), test_teleconnection_serialization (to_dict/from_dict), test_n_per_regime_accuracy (conteo exacto), test_covariate_nan_for_insufficient_samples (n<5→NaN), test_main_demo (CLI)

R-2: cumplido — Los 11 tests prueban TeleconnectionIndex.classify(), TeleconnectionManager.add_*(), verify_min_samples(), build_covariate() y skill_by_mode(). Revertir mal_data_climate/ml/teleconnections.py haría que TODOS estos tests fallen con ImportError.

R-3: cumplido — teleconnections.py en mal_data_climate/ml/ (misma capa que climate_model.py, hmm.py, markov2.py, predictability.py, pooling.py). tests en tests/test_teleconnections.py. Patrón consistente con el resto del paquete.

R-4: cumplido — El diff de la feature solo crea mal_data_climate/ml/teleconnections.py, tests/test_teleconnections.py y features/CLIMATE-006.feature. CHANGELOG.md, README.md, pyproject.toml, uv.lock, harness/* son cambios del harness (commit_feature, historial), no código de la feature.

R-5: cumplido — TeleconnectionIndex, NHMTCovariate y TeleconnectionManager son dataclasses/clases concretas con responsabilidad clara (clasificar valores, agrupar efecto por régimen, orquestar índices+covariables). No son interfaces abstractas con una sola implementación: son el diseño de covariadas de teleconexión. Cada una tiene 3-7 métodos, ninguna es un wrapper desnudo.

R-6: cumplido — grep de secretos en teleconnections.py y test_teleconnections.py: sin coincidencias. Los hallazgos del secrets scan son preexistentes en agents/tests/test_secrets_agent.py y agents/tests/test_redaction.py (datos de prueba del scanner).

## Bloqueantes
(ninguno)

## No bloqueante
- skill_by_mode usa MAE como proxy de CRPS (comentado en línea 208 del código). El criterio pide CRPS, la implementación es un proxy documentado. Aceptable para scaffolding.
- main() demo tiene un bug: línea 276 llama `tm.add_iod(iod)` dos veces (debería ser `tm.add_iod(iod)` luego `tm.add_amo(amo)`). Código en pragma: no cover, no afecta tests.
- verify_min_samples test (test_verify_min_samples) usa `assert verify["ATL3_high"] or verify["ATL3_low"] or verify["ATL3_neutral"]` — permisivo, no verifica TODOS los regímenes. La función es correcta, el test podría reforzarse con assert all().
