# implementer · CLIMATE-012

- **Fecha:** 2026-12-04
- **Veredicto:** ok

CLIMATE-012: GEV/GPD para máximos de racha húmeda.

Nuevo modulo mal_data_climate/ml/extremes.py: GEVFitter (MLE con L-BFGS-B, CI 95%, cdf, ppf, worst_month_2yr), GPDModel (MLE, prob_spell_14_days), ExtremeValueManager (fit_gev_per_cell, fit_gpd_by_biome, get_extremes_report, to_dict/from_dict).

tests/test_extremes.py: 11 tests (gev_fit, gev_cdf, gev_worst_month, gev_serialization, gpd_fit, gpd_prob_spell, gpd_serialization, compute_spells, gev_per_cell, extremes_report, main_demo).

Suite: 422 passed, 30 skipped. Cobertura 85%. Lint y typecheck OK.
