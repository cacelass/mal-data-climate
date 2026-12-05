# implementer · CLIMATE-007

- **Fecha:** 2026-12-05
- **Veredicto:** ok

CLIMATE-007: híbrido SEAS5 + Markov×ENSO.

Nuevo modulo mal_data_climate/ml/hybrid_seas5.py:
- SEAS5Forecast: pronóstico dinámico (ensemble, mean, spread)
- MarkovENSO: pronóstico estadístico (transition_matrix, enso_weights)
- HybridForecast: combina ambos con lambda_fusion
- HybridManager: carga, fusiona, estima lambda OOS, compara vs Markov solo

tests/test_hybrid_seas5.py: 8 tests (seas5, markov_predict, hybrid, manager, lambda_oos, compare, serialization, demo).

Suite: 448 passed, 30 skipped. Lint y typecheck verdes.
