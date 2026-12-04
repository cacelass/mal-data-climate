# implementer · GLOBAL-010

- **Fecha:** 2026-12-04
- **Veredicto:** ok

GLOBAL-010: seguimiento de coste de ejecucion.

Nuevo modulo mal_data_climate/utils/cost_tracker.py: DatasetCost (bytes/GB calculados), CostTable (totales, serializacion, to_dict, save, from_dict), Budget (consume, has_budget, exhausted), CostTracker (set_budget, simulate_window con budget_check, add_excluded, get_report, save_report).

tests/test_cost_tracker.py: 13 tests (dataset_cost, cost_table properties/serialization/save, budget consume/exhausted_gb/exhausted_hours/has_budget, cost_tracker/exclusion/save_report, budget_serialization, main_demo).

Suite: 435 passed, 30 skipped. Lint y typecheck verdes.
