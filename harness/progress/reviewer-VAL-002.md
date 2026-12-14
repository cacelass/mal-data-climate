# reviewer · VAL-002

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — Criterios VAL-002 verificados ejecutando, no leyendo: (1) anti-fuga: test_perturbing_future_does_not_change_forecast_at_origin + test_climatology_uses_only_train verdes dentro de `OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_walk_forward.py -q` = 15 passed; código entrena solo con [:origin]. (2) CRPS/skill: JSON con by_biome_horizon=15 entradas (horizontes 1,3,6,12,24 x 3 biomas) y by_biome_horizon_season=30 (dry/wet); recalculado S=1-CRPS_model/CRPS_clim en todas las entradas, error máximo 0.0. (3) PIT: counts suman 795 (=overall n), fracciones suman 1.0; block bootstrap por años determinista (tests TestBlockBootstrap verdes). (4) models/baseline_metrics_real.json: source literal "synthetic_fixture" (!= "real"), fixture_sha256 y config_sha256 de 64 hex y RECALCULADOS desde el código actual coinciden con el JSON (match True/True); nota presente. (5) run_hindcast(fechas DatetimeIndex, Mapping bioma->array, ENSO opcional) no depende de la fixture: el test anti-fuga le pasa arrays genéricos ajenos a la fixture y valida longitudes/finitud; sustituir arrays reales no exige tocar el módulo. (6) Limitación escrita en la nota del JSON y en build_demo_payload: fixture sintética, NO datos reales CHIRPS/ERA5/ENSO/DEM/GSW, el nombre del fichero no implica fuente real y para datos reales hay que correr run_hindcast con arrays reales — el skill del JSON es skill sobre fixture, no skill real demostrado. Ruff: All checks passed. mypy --strict mal_data_climate/evaluation/: Success, 3 ficheros.
R-2: cumplido — tests/test_walk_forward.py (15 passed) muerde si se revierte: CRPS analítico exacto (2.337 a z=0), anti-fuga (perturbar >=origin debe dejar mu/sigma invariantes pero obs distinta), skill>0 en fixture conocida, bootstrap determinista con semilla, y TestDemoJson exige source=="synthetic_fixture" y != "real" con hashes hex de 64.
R-3: cumplido — código donde le toca: mal_data_climate/evaluation/walk_forward.py genérico sin conocimiento de fuente, hindcast.py con run_hindcast como frontera; tests en tests/; JSON de evidencia en models/ generado por run_demo. Un dueño por recurso dentro del alcance.
R-4: cumplido (acotado) — alcance VAL: mal_data_climate/evaluation/{__init__,walk_forward,hindcast}.py, tests/test_walk_forward.py, models/baseline_metrics_real.json. Resto del árbol sucio ignorado por instrucción expresa del líder (agentes en paralelo); sin gate ni suite completa por la misma instrucción acotada.
R-5: cumplido — sin abstracción anticipada: funciones concretas y dataclasses de datos; ninguna interfaz con una sola implementación. No bloqueante: crps_ensemble/persistence_forecast exportados sin uso en el pipeline principal (utilidades de métrica/benchmark testeadas).
R-6: cumplido (acotado) — grep -I sobre los ficheros VAL en texto: sin secretos ni rutas absolutas hardcodeadas; la única ruta es Path(__file__).parents[2] dinámico en main(). Ruff y mypy --strict limpios (ver R-1).

## Bloqueantes
(ninguno)

## No bloqueante
PIT con ligera forma en U en la fixture (counts JSON: primer bin 51, último 105 sobre 795) sin test formal de uniformidad — el criterio pide PIT de calibración, presente, no uniformidad. Cobertura acotada del pytest: hindcast 85%, walk_forward 76%. Veredicto acotado por instrucción del líder: no se ejecutó harness gate ni suite completa; certeza 0.85 refleja ese alcance (hashes recalculados y aritmética del JSON verificadas de forma independiente en esta sesión). VAL-001 sigue siendo la vía para la corrida con datos reales.
