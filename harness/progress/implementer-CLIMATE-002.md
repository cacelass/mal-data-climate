# implementer · CLIMATE-002

- **Fecha:** 2026-12-03
- **Veredicto:** ok

CLIMATE-002: pooling jerárquico estilo Maher (1982).

Nuevo modulo mal_data_climate/ml/pooling.py: HierarchicalPool con fit (MLE por bioma, shrinkage dinamico de varianza), predict (mezcla convexa log-scale), log_likelihood, shrinkage_summary, to_dict/from_dict.

docs/knowledge/matematicas/1982_MAHES_POISSON_MODEL.md: documentacion completa (problema, modelo, shrinkage, estimacion, criterios, referencias).

tests/test_pooling.py: 8 tests (fit reduce variance, shrinkage bioma, predict, shrinkage meaningful, log_likelihood, from_to_dict, main_demo, main_demo_save).

Suite: 349 passed, 30 skipped. Cobertura 82%. Lint y typecheck verdes.
