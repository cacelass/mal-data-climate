# implementer · CLIMATE-011

- **Fecha:** 2026-12-06
- **Veredicto:** ok

CLIMATE-011: escenarios what-if implementado.\n\nNuevo modulo mal_data_climate/ml/scenarios.py:\n- ScenarioHook + WarmingScenario + ENSODoubledScenario (ganchos parametrizados)\n- ScenarioManager: add_scenario, simulate, run_scenario, compare_scenarios, get_summary\n- ScenarioResult: trayectorias + estadisticas (mean, p95, p05, serialization)\n\ntests/test_scenarios.py: 10 tests (warming apply, enso apply, manager add/simulate/run, result to_dict, compare scenarios, summary, demo, mean_end increases).\n\nSuite: 458 passed, 30 skipped. Lint y typecheck verdes.
