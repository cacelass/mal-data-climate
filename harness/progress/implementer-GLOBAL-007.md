# implementer · GLOBAL-007

- **Fecha:** 2026-12-06
- **Veredicto:** ok

GLOBAL-007: estrategia de coste de la serie diaria implementado.\n\nNuevo modulo mal_data_climate/ml/daily_cost_strategy.py:\n- DailyReader: workers acotados, cache por (celda, mes), request counting\n- PentadalSource: fuente alternativa con documentacion de perdida de resolucion 7-14 dias\n- YearSamplingConfig: muestreo de anos\n- SkillImpact: delta skill sampling vs full, is_significant\n- DailyCostStrategy: process_package, run_year_sampling, generate_report\n\ntests/test_daily_cost_strategy.py: 12 tests (cache, different months, request stats, pentadal aggregate, year sampling config, skill impact, add cell, process package, year sampling, report, demo).\n\nSuite: 495 passed, 30 skipped. Lint y typecheck verdes.
