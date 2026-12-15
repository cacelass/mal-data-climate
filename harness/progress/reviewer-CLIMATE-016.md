# reviewer · CLIMATE-016

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6) — revisión ACOTADA (sin gate ni suite completa, por instrucción del líder: feature pending, agentes paralelos HYDRO-001/KNOW-002)
R-1: cumplido — (1) QM-BC OOS fit solo-train (qm_bc.py:539-544 usa solo mascaras train; climatologia train :533-537) y demo ejecutado por el reviewer reproduce ΔCRPSS BC vs crudo global +0.1844 y 36/36 estratos bioma×mes positivos (min guinean m02 +0.0105); (2) kill-criterion real en código: PF_JUSTIFICATION_THRESHOLD=0.02 (:63), pf_justified=bool(delta_global>=threshold) (:761); demo: ΔCRPSS PF vs BC=-0.2729 -> pf_justified=False; (3) guarda anti-colapso: n_particles<MIN_PARTICLES_PF=20 -> fallback a BC (:656-664) y ESS<0.5N -> shrink a climatologia (:703-706), ESS_THRESHOLD=0.5 coincide con ParticleFilter.resample_threshold=0.5 (particle_filter.py:38); (4) decisión en docs/references/17-qm-bc.md con §6 honesto: sintético, no skill real (§1, §6.1).
R-2: cumplido — tests/test_qm_bc.py: 18 passed (OMP_NUM_THREADS=1, ejecutado por reviewer). Test de envenenamiento test_walk_forward_never_fits_on_validation_reference (:162-173): muta reference_prob de validación a 0.99 y el resultado es idéntico; si fit tocara validación, fallaría. test_pf_kill_criterion_verdict_logic y test_synthetic_evaluation_pf_not_justified fijan el umbral y pf_justified=False. Revertir qm_bc.py rompe los imports.
R-3: cumplido — código en mal_data_climate/ml/qm_bc.py junto al ParticleFilter CLIMATE-008 que reutiliza por import; cero diff en particle_filter.py (git diff HEAD vacío, no aparece en git status). Un dueño por recurso dentro del alcance revisado.
R-4: cumplido (acotado a los 3 ficheros de la feature) — git status: solo ?? docs/references/17-qm-bc.md, ?? mal_data_climate/ml/qm_bc.py, ?? tests/test_qm_bc.py. Sin tocar PF ni harness. No se audita el diff global por agentes paralelos.
R-5: cumplido — clase concreta QuantileMappingBiasCorrector sin interfaz especulativa; aliases correct/apply son wrappers triviales (observación no bloqueante).
R-6: cumplido — grep de /home/, password, api_key, secret en qm_bc.py y test_qm_bc.py: sin matches. Ruff check limpio; mypy --strict Success en qm_bc.py (ejecutados por reviewer). No se ejecutó secrets scan global (fuera del alcance acotado).
R-7 (rubric.py): cumplido — cifras del doc reproducidas ejecutando --demo semilla 42: +0.1844 global (leads +0.1733/+0.2033/+0.1759), PF vs BC -0.2729 (leads -0.0385/-0.4155/-0.3682), ESS shrink 0.31; coinciden con §1 y §5 de 17-qm-bc.md.

## Bloqueantes
(ninguno dentro del alcance acotado)

## No bloqueante
- GATE: harness gate / init.sh NO ejecutado por instrucción explícita del líder (revisión acotada, feature pending). El cierre con harness finish deberá verificar GATE-1..4 en su momento.
- Fixture sintética con sesgo afín construido: recupera por construcción; el doc (§6.1) lo declara y no vende skill real. Nada de SEAS5/CHIRPS demostrado.
- PF evaluado es categórico/secuencial con transición ad hoc (persistencia 0.80), no el PF de Tanguy sobre estados hidrológicos; doc §6.7 lo declara. La derrota pese a ventaja secuencial sostienen el veredicto en esta fixture.
- μ.cert=0.85: evidencia reproducible completa en alcance acotado, sin gate global.
