# implementer · CLIMATE-006

- **Fecha:** 2026-12-03
- **Veredicto:** ok

CLIMATE-006: teleconexiones ATL3, IOD, AMO como covariables NHMM.

Nuevo modulo mal_data_climate/ml/teleconnections.py: TeleconnectionIndex con classify (bajo/neutral/alto), NHMTCovariate con compute_effect, TeleconnectionManager con add_atl3/add_iod/add_amo, verify_min_samples (n>=30), build_covariate, skill_by_mode, to_dict/from_dict.

tests/test_teleconnections.py: 11 tests (atl3_classify, iod_classify, amo_classify, manager, verify_min_samples, build_covariate, skill_by_mode, serialization, main_demo, n_per_regime_accuracy, covariate_nan).

Suite: 401 passed, 30 skipped. Cobertura 84%. Lint y typecheck verdes.
