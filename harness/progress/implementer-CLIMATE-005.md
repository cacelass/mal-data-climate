# implementer · CLIMATE-005

- **Fecha:** 2026-12-03
- **Veredicto:** ok

CLIMATE-005: Markov de orden 2 para captura de rachas.

Nuevo modulo mal_data_climate/ml/markov2.py: MarkovChainOrder2 con from_states, fit (Dirichlet smoothing), predict_next (condicional al par prev/curr), predict_next_state, simulate (Monte Carlo), spell_lengths (longitudes de rachas), compare_distributions (Geometric/NegBinomial via moments), accuracy_1vs2, to_dict/from_dict.

tests/test_markov2.py: 10 tests (from_states, predict_next, accuracy_1vs2, predict_next_state, simulate, spell_lengths, compare_distributions, from_to_dict, main_demo, main_demo_compare).

Suite: 359 passed, 30 skipped. Cobertura 83%. Lint y typecheck verdes.
