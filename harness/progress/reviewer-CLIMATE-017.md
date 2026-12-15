# reviewer · CLIMATE-017

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — contra los criterios enmendados de CLIMATE-017 (no CLIMATE-015): (1) fusión BCSD 0-6 + Markov×ENSO 7-24 con λ por bioma (demo: savanna 0.7 · semi_arid 0.3 · rainforest 0.8, idénticos a docs:173); (2) CRPSS precipitación bioma×lead 0-6 en docs:156-162 = salida --demo literal, fixture etiquetada; (3) CRPSS ACTIVACIÓN (fix C2): umbrales savanna≥100/semi_arid≥50/rainforest≥200 (código:99, docs:120-124), prob=fracción miembros ≥umbral, Brier skill vs climatología de activación (:409-441); tablas BCSD 0-6 (docs:164-171) y fusionado leads clave (docs:183-189) idénticas a --demo; (4) gate por bioma×lead degrada y registra en ambas variables; (5) sonda probe_wdcc_access (:906, --probe-wdcc) documenta login/downloadInfo=null, sin descarga real declarada; (6) interfaz (miembros,leads,celdas) sin cambios (test 51 miembros verde dentro de los 24).
R-2: cumplido — 24 passed (OMP=1), 7 tests nuevos de activación que muerden si se revierte: casos conocidos Brier exactos (perfecto=1, climatología=0, invertido=-3), umbral inclusivo ≥, gate degrada a prob. climatológica 0.4 y registra, fusionado L24 ≤0 en los 3 biomas.
R-3: cumplido — activación vive en el mismo módulo ml/seas5_bcsd.py con definición ÚNICA (DEFAULT_ACTIVATION_THRESHOLDS_MM) reutilizada por probabilidad/observada/climatología/CRPSS/gate; reusa BiomeLeadGate y ENS-001. Un dueño por recurso.
R-4: cumplido — git status acotado: solo los 3 ficheros de la feature (??), sin cambios fuera de alcance; agentes paralelos no tocados.
R-5: cumplido — sin abstracción anticipada: mismo BiomeLeadGate para ambas variables (tabla propia por variable); ActivationForecast es contenedor de resultado, no interfaz de una implementación.
R-6: cumplido (acotado) — grep /home/|password|secret|api_key|token en los 3 ficheros: sin hits. Sin suite completa ni gate por instrucción acotada.

## Verificación numérica independiente (no solo grep)
grep activation|activación: código 69 hits, tests 34, docs 35. Además recomputé el Brier a mano desde la fixture (sin activation_crpss_by_biome_lead): semi_arid BCSD L6 = 0.1413 (doc 0.14) y savanna fusionado L12 = -0.4330 = act_table (doc -0.43). Gate de activación sobre el caso fusionado: L12 savanna prob gateada 0.6458 = climatología de activación (raw 0.4400); L24 0.6875 = climatología (raw 0.1600); degradados registrados savanna [7,10-24], semi_arid [11-24], rainforest [9,10,11-24] = demo y docs:196-197. L12/L24 negativos en fusionado en los 3 biomas (precip aún positiva en L12: gates no intercambiables, docs:198-200).

## Bloqueantes
(ninguno — vacío; aprobado contra el contrato enmendado de CLIMATE-017)

## No bloqueante
- λ y climatología de activación se estiman sobre el mismo pool hindcast (sin split/leave-one-out): ya declarado en limitaciones (docs:302-317); antes de uso operativo con datos reales, recalibrar umbrales 100/50/200 y fijar referencia con criterio.
- Ingesta real WDCC sigue pendiente de credenciales/humanos: explícitamente follow-up en la descripción enmendada, no parte de este contrato.
- Feature pending en backlog a la espera del líder (como CLIMATE-015).

## Evidencia ejecutada en esta sesión
- OMP_NUM_THREADS=1 uv run pytest tests/test_seas5_bcsd.py -q → 24 passed in 3.99s
- uv run ruff check mal_data_climate/ml/seas5_bcsd.py tests/test_seas5_bcsd.py → All checks passed!
- uv run mypy --strict mal_data_climate/ml/seas5_bcsd.py → Success: no issues found in 1 source file
- --demo → tablas precipitación y ACTIVACIÓN BCSD 0-6 y fusionado (L0/L3/L6/L12/L24) idénticas a docs:156-189; degradados de ambas variables = docs:191-197
- Recomputación manual Brier (snippet independiente) → semi_arid BCSD L6 0.1413; savanna fusionado L12 -0.4330; probs gateadas L12/L24 = climatología de activación
