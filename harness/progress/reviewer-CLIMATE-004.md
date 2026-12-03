# reviewer · CLIMATE-004

- **Fecha:** 2026-12-03
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — 9 tests en test_hmm.py pasan (fit, viterbi, HMM>Markov, crps_by_state, accuracy, serialización, demo, 3 estados, log_likelihood). Criterio 1: HMM(K=2-4) en hmm.py con n_states configurable. Criterio 2: test_hmm_improves_over_markov genera datos con fases sintéticas (mu=1.0 vs mu=5.0, duración 30-80 días) y verifica improvement < 0. Criterio 3: crps_by_state (CRPS por estado + global) y compare_vs_markov (HMM vs bins observados). Criterio 4: docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md con estructura, EM, Viterbi, limitaciones.
R-2: cumplido — verifiqué manualmente: al deshabilitar el método viterbi de hmm.py, test_viterbi_returns_valid_states falla con AttributeError ('HMM' object has no attribute 'viterbi'). test_hmm_improves_over_markov también depende directamente de la implementación (compara CRPS HMM vs Markov).
R-3: cumplido — hmm.py en mal_data_climate/ml/ (capa ML, junto a climate_model.py, markov2.py, pooling.py). test_hmm.py en tests/. Un dueño por recurso: la clase HMM es el único punto de acceso al modelo.
R-4: cumplido — 3 ficheros: mal_data_climate/ml/hmm.py (nuevo), tests/test_hmm.py (nuevo), docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md (nuevo). Sin reformateos ni cambios en otros módulos.
R-5: cumplido — HMM es una dataclass con implementación concreta. Sin interfaces, sin ABCs, sin factory functions abstractas. La serialización (to_dict/from_dict) es persistencia, no abstracción anticipada.
R-6: cumplido — `secrets scan` en los nuevos ficheros: 0 hallazgos. `grep` de AKIA/eyJ/BEGIN/password: 0 coincidencias. Rutas absolutas: 0.

## Bloqueantes
(ninguno)

## No bloqueante
- El spec (features/CLIMATE-004.feature) menciona "transition.py" en los escenarios S1 y S3, pero la implementación vive en `hmm.py`. Es un error del contrato, no del código. El dueño del spec es `harness`, debería actualizar la mención a `hmm.py` si se quiere consistencia.
- hmmm.py tiene 96% cobertura de línea (8 miss sobre 201 stmt): líneas 117, 126-127, 156, 270, 344, 399-400. Las líneas 399-400 son el else del main (sin --demo), y 117/126-127/156 son ramas de fallback de numeración (s=0 en alpha, xi_sum=0). La mayoría son paths de seguridad que no es práctico testear sin inyectar condiciones patológicas.
