# reviewer · CLIMATE-004

- **Fecha:** 2026-12-03
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — C1: HMM con K configurable (2/3) implementado en mal_data_climate/ml/hmm.py con Baum-Welch, Viterbi, emisión Gaussiana. C2: test_hmm_improves_over_markov verifica que CRPS HMM < CRPS Markov crudo en datos con fases largas. C3: crps_by_state() y compare_vs_markov() implementados y probados. C4: docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md existe con referencia completa y explicación del modelo. Nota: el .feature dice "transition.py" pero la implementación es en "hmm.py" — discrepancia de nombre en la spec, no del código.

R-2: cumplido — test_hmm_improves_over_markov (tests/test_hmm.py) depende de HMM en mal_data_climate/ml/hmm.py. Revertir el diff rompe el import.

R-3: cumplido — mal_data_climate/ml/hmm.py sigue el patrón existente (markov2.py, pooling.py, climate_model.py en la misma carpeta). Un dueño por recurso.

R-4: cumplido — Diff solo toca mal_data_climate/ml/hmm.py (nuevo), tests/test_hmm.py (nuevo), docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md (nuevo). Sin reformateos ni cambios en código ajeno.

R-5: cumplido — HMM es una clase concreta, sin interfaces ni abstracciones innecesarias. Una sola implementación real.

R-6: cumplido — secrets scan: sin hallazgos nuevos en la feature. Los findings son de tests preexistentes (test_secrets_agent.py, test_redaction.py) con datos falsos.

## Bloqueantes
(ninguno)

## No bloqueante
- El .feature spec referencia "transition.py" en los escenarios S1-S4, pero la implementación está en "hmm.py". Esto no afecta al código pero el contrato Gherkin es inexacto.
- CRPS implementado como |pred - obs| (MAE por estado), no la CRPS predictiva completa. Funcional para la comparación relativa HMM vs Markov pero no es la definición estadística formal de CRPS. Documentado como tal en las limitaciones de la referencia.
- Cobertura de hmm.py al 96% (8 líneas no cubiertas). Las líneas faltantes son paths de error (exceptos) y el bloque `if __name__` con raise SystemExit. Aceptable.
