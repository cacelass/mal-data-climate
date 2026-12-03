# implementer · CLIMATE-004

- **Fecha:** 2026-12-03
- **Veredicto:** ok

CLIMATE-004: HMM con estados latentes (Hughes & Guttorp 1994).

Nuevo modulo mal_data_climate/ml/hmm.py: HMM con 2-4 estados latentes, emisión Gaussiana, entrenamiento Baum-Welch (EM) con forward-backward escalado, decodificación Viterbi, CRPS por estado, comparación OOS con Markov crudo (bins).

tests/test_hmm.py: 9 tests (fit, viterbi, improve over markov, crps, accuracy, from_to_dict, main_demo, 3 states, ll increases).

docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md: documentación del modelo NHMM.

Suite: 368 passed, 30 skipped. Cobertura 83%. Lint y typecheck verdes.
