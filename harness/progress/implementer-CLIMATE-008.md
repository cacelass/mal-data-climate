# implementer · CLIMATE-008

- **Fecha:** 2026-12-03
- **Veredicto:** ok

CLIMATE-008: filtro de partículas con re-weighting mensual.

Nuevo modulo mal_data_climate/ml/particle_filter.py: ParticleFilter con simulate_initial, update_weights (log-likelihood), resampling (N_eff), predict_pdf (PDF por estado), correct_with_observation (drift correction), accuracy ponderada, to_dict/from_dict.

tests/test_particle_filter.py: 9 tests (simulate, update_weights, resample, predict_pdf, correct, accuracy, from_to_dict, main_demo, monthly updates).

Suite: 377 passed, 30 skipped. Cobertura 84%. Lint y typecheck verdes.
