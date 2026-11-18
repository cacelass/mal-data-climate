# implementer · GLOBAL-005

- **Fecha:** 2026-11-18
- **Veredicto:** ok

GLOBAL-005: pool incremental de transiciones por bioma.

Nuevo modulo mal_data_climate/ml/transition_pool.py: TransitionPool persistente (JSON) con add/add_many, counts, estimate (suavizado Laplace), skill_by_bioma, save/load. Estimacion por celda no se intenta (muestras insuficientes); se usa prior de bioma.

tests/test_transition_pool.py: 9 tests (add, validacion, counts, estimate row-sums, reproducibilidad, persistencia, add_many, skill, main demo).

Suite: 338 passed. Lint y typecheck verdes.
