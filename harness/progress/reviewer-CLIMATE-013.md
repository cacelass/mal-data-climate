# reviewer · CLIMATE-013

- **Fecha:** 2026-10-29
- **Veredicto:** aprobado
- **Certeza:** 0.95

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — 28 tests pasan. Verificación directa:
  - build_transition_matrices(100m,50c) devuelve 36 matrices con claves (start_state, ensos_idx, biome_idx) -> 3-tupla, 216 params totales (confirmado ejecutando la función con datos sintéticos).
  - train_lightgbm_model recibe y_test y calcula test_r2=-0.0062 (real, no perfecto sobre 0.99).
  - compare_models con degradation=20.0% devuelve autoriza_purga=False (umbral <20% estricto).
  - compare_models con degradation=19.0% devuelve autoriza_purga=True.
  - SpatialBlock.from_grid usa np.digitize en lat/lon para asignar bloques geográficos (no CV aleatorio).
  - FeaturesClimate acumula 27 features (12 CHIRPS mensual + 4 diario + 4 DEM + 1 GSW + 6 ENSO).
  - 231 tests del suite global pasan.

R-2: cumplido — 28 tests en tests/test_climate_model.py cubren los 9 criterios. Los bugs corregidos del round anterior tendrían tests fallidos si se revirtieran: test_todas_36_matrices fallaría con 12 matrices, test_lightgbm_entrena fallaría con test_r2=1.0 (perfecto).

R-3: cumplido — mal_data_climate/ml/climate_model.py y ml/__init__.py en su módulo. tests/test_climate_model.py en tests/. Un dueño por recurso: implementer solo tocou los ficheros nuevos.

R-4: cumplido — git status --short muestra solo ficheros nuevos (??): mal_data_climate/ml/, tests/test_climate_model.py, docs/knowledge/03-hybrid-model.md, y harness/progress/ actualizados. Sin reformateo ni cambios en código existente.

R-5: cumplido — Las clases (Estado, Umbrales, MatrizTransicion, FeaturesClimate, SpatialBlock) son datacontainers concretos con una sola implementación real. No hay interfaces abstractas, no hay abstracción anticipada. La función train_lightgbm_model llama directamente a lgb.LGBMRegressor sin capa de abstracción.

R-6: cumplido — secrets scan devuelve warnings pero todos los hallazgos son en test fixtures preexistentes (agents/tests/test_secrets_agent.py, agents/tests/test_redaction.py) con claves falsas para testeo. Ningún secreto en los nuevos ficheros de la feature.

## Bloqueantes
(ninguno — gate OK, tests verdes, rúbrica completa)

## No bloqueante
- La función pooling_jerarquico tiene una simplificación: el shrinking se calcula como count_transiciones_por_bioma(n_celdas, 12) que pasa n_meses=12 fijo en vez de un parámetro. En producción esto debería recibir n_meses real. No bloquea porque el modelo es un placeholder y la lógica de shrinking (<500 vs >=500) es correcta.
- El docstring de climate_model.py menciona "XGBoost" pero se usa LightGBM. Pequeña inconsistencia textual no funcional.
- El threshold de purga usa < 20.0 (estricto), consistente con el criterio 9 "<20% R2". El test test_veredicto_si_degradacion_20_porc confirma que exactamente 20% deniega.
- μ.cert = 0.95: los tests sintéticos prueban la lógica pero no los datos reales. La arquitectura y el contrato están correctos, pero la validación con datos reales es el siguiente paso natural.
