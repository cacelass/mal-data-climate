# implementer · CLIMATE-013

- **Fecha:** 2026-10-25
- **Veredicto:** ok

CLIMATE-013 implementado con datos sintéticos. Estructura del modelo hibrido: 3 estados (SECO/TRANSITORIO/HUMEDO) con umbrales desde percentiles, MatrizTransicion 3x3 con smoothing Laplace (6 params), build_transition_matrices por ENSO x biome, pooling_jerarquico Maher con shrinking factor, SpatialBlock para CV espacial (no random), FeaturesClimate (~27 features: 12 CHIRPS mensual + 4 diario + 4 DEM + 1 GSW + 6 ENSO), train_lightgbm_model (LightGBM ya que XGBoost no esta disponible), compare_models con umbral de 20% de degradacion, veredicto automatico. Tests: 28 tests (3 estados, etiquetado, 36 matrices x 6 params, cuantificacion muestras, block CV, 27 features, lightgbm entrena, pooling jerarquico, comparacion modelos, veredicto 20%). Pendientes con datos reales: umbrales desde CHIRPS diario (solo 2023-2024), features reales (DEM, GSW), validacion con datos crudos. Evidencia: 231 passed, 30 skipped.
