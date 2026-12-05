# implementer · GLOBAL-004

- **Fecha:** 2026-12-06
- **Veredicto:** ok

GLOBAL-004: bucle de exploracion por punto implementado.\n\nNuevo modulo mal_data_climate/ml/exploration.py:\n- ExplorationPoint, Depression, EvaluationResult, ExpansionProposal, Budget, ExplorationState, ExplorationLoop\n- explore_step(): descarga ventana, detecta depresiones, evalua CRPS/Brier, propone expansion\n- is_done(): presupuesto agotado o skill degradeando (3 CRPS crecientes)\n- persist()/resume(): estado persistente en JSON\n- main --demo: ejecuta 20 pasos con datos sinteticos\n\ntests/test_exploration.py: 13 tests (serialization, budget constraint, expansion 3 modos, skill history, degradation, run max steps, summary, persist/resume, demo).\n\nSuite: 471 passed, 30 skipped. Lint y typecheck verdes.
