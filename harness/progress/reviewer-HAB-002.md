# reviewer · HAB-002

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — (1) docs/references/12-enpeu-charcas.md §1: 18 variables clasificadas reutilizable/sustituible/inaplicable con justificación por variable. (2) enpeu.py build_dataset: features de terreno + targets depth_m/duration_days, reproducible, hash sha256 canónico features+targets+config (líneas 252-262); mi run del demo reproduce el hash 586114feae8592383822909b65f4e7bffc65b1761f3c754ed1e697047707d50d del doc; sin DEM real: fixture sintética etiquetada synthetic_physical_rule_fixture_NOT_real_data, builder acepta registros con targets observados — caveat presente en docstring, doc (§Contexto honesto, §4) y banner del demo. (3) MODEL_ORDER mean_baseline→physical_rule→RF→HistGBM declarado antes de modelar (líneas 73-78, evaluate_models 517-528); tabla R2/RMSE/MAE ambos targets reproducida en mi demo; validación espacial por bloques (spatial_block_folds asigna bloques completos). (4) Permutation importance + PDP sobre mejor ML (RF ambos targets); veredicto doc: ML NO aporta — sostenido por la tabla y mi rerun: RF depth RMSE 0.0249 vs regla 0.0197, duration 2.8740 vs 2.7597. (5) Doc cabecera líneas 3-13: atribución ANFAIA/En-Peu, repo sin LICENSE, se reutiliza el método y el diseño, no el código ni los datos.
R-2: cumplido — 17 passed; tests que fallarían al revertir: hash reproducible/sensible (test_builder_hash_reproducible_and_sensitive), ningún bloque partido train/test (test_spatial_folds_never_split_a_block_and_cover_every_sample_once, asserts disjuntos + cobertura exacta), baseline primero (MODEL_ORDER[0]==mean_baseline), doc con hash y veredicto fijados.
R-3: cumplido — código en mal_data_climate/habitat/enpeu.py junto a query.py; test en tests/test_habitat_enpeu.py; doc en docs/references/12-enpeu-charcas.md (secuencial tras 11). Un dueño por recurso respetado.
R-4: cumplido — git status acotado a los 3 ficheros: los tres untracked nuevos, ningún tracked modificado; contenido exclusivamente HAB-002 (builder, folds, modelos, explicación, demo, doc). Sin tocar ficheros de otros agentes.
R-5: cumplido — sin interfaces/ABC/protocolos ni plugin points; dataclasses concretas y factory interna _make_model con 2 implementaciones reales (RF, HistGBM).
R-6: cumplido — grep acotado sobre los 3 ficheros sin rutas absolutas (/home/, /Users/) ni secretos; único match: variable llamada token en el test (línea 246). Sin scan completo del repo por alcance acotado impuesto.

## Evidencia ejecutada en esta sesión
- OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_habitat_enpeu.py -q → 17 passed in 23.75s
- uv run ruff check mal_data_climate/habitat/enpeu.py tests/test_habitat_enpeu.py → All checks passed!
- uv run mypy --strict mal_data_climate/habitat/enpeu.py → Success: no issues found in 1 source file
- Demo (python -m mal_data_climate.habitat.enpeu --demo) ejecutado por mí: hash, tabla R2/RMSE/MAE, permutación top3 y PDP de geom_depth_m idénticos a los del doc §3.

## Gate
No ejecutado: verificación acotada por instrucción expresa del líder (sin suite completa ni gate, otros agentes en paralelo en otros ficheros, feature aún blocked en el arnés). La puerta completa corresponde al líder al cerrar la feature.

## Bloqueantes
ninguno

## No bloqueante
- Criterio 2 cumplido a nivel contrato/API: no hay dataset real de depresiones a 30 m en el repo; demo/test usan la fixture sintética etiquetada y el builder acepta registros reales con targets observados. Está declarado honestamente (módulo, doc, demo); el propio doc exige repetir el protocolo con datos reales antes de adoptar o descartar el ML.
- El hash no incluye lat/lon (features+targets+config): misma tabla en distinta ubicación daría el mismo hash. No afecta a reproducibilidad/sensibilidad exigidas; se anota por si se quiere endurecer el versionado.
- Bloques adyacentes pueden caer en folds distintos (sin buffer espacial): limitación ya documentada en código (línea 353-354) y doc §4.
- μ.cert = 0.9
