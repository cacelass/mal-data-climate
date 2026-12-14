# reviewer · GLOBAL-012

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rubrica R-1..R-6)
R-1: cumplido — C1: ZONES tipadas (3: south_humid/central_transition/north_dry) con biome/rainfall_regime/transmission/justification + semilla/radio en pilot.py y tabla md; test_three_zones_with_explicit_criteria. C2: PilotConfig 6 GB/zona y 20 GB total (3x6=18<=20), measure_disk_bytes os.walk+st_blocks/st_size sin subprocess du. C3: _run_zone_pilot corre ExplorationLoop (GLOBAL-004) por zona y reporta estimated_gb, wall_hours, nodes_visited, requests (+totales); JSON data_nature=simulated_no_network, is_demo=true, mode=demo con assumptions/limitations. C4: purge_raw_cache hace rmtree real de cache/, mide derivado (tests: cache no existe, raw_after=0, freed>0, derived_under_budget). C5: evaluate_verdict go solo si por-zona+total+derivado caben; md veredicto GO condicionado a contabilidad simulada, con limitaciones explicitas. Evidencia ejecutada (acotada, por instruccion del lider): pytest tests/test_pilot.py -q = 16 passed; ruff limpio; mypy --strict pilot.py limpio. Cifras md/JSON coinciden (5 pasos/zona, 39265 B/zona, 40960 B cache purgada, 12288 B derivado).
R-2: cumplido — tests/test_pilot.py importa pilot (revertir el modulo rompe la suite) y aserta purga real (cache_exists==False, freed>0), derivado sobre presupuesto detectado, y ramas no-go por zona y por total en evaluate_verdict.
R-3: cumplido — codigo en mal_data_climate/ml/pilot.py junto a exploration.py (GLOBAL-004), reutiliza Budget/ExplorationLoop sin duplicar; measure/purge con un solo dueno (este modulo); descargas simuladas, sin red ni subprocess du.
R-4: cumplido — git status acotado a los 4 ficheros de la feature muestra solo esos 4 como nuevos (pilot.py, test_pilot.py, 11-piloto.md, 11-piloto-resultado.json); sin reformateos fuera de alcance. (Resto del arbol: trabajo de otras features en paralelo, ignorado por instruccion.)
R-5: cumplido — dataclasses concretas PilotZone/PilotConfig/ZonaResult; ninguna interfaz/ABC extraida con una sola implementacion; windows_per_step=1 es contabilidad de peticiones, no abstraccion especulativa.
R-6: cumplido — grep acotado en pilot.py y test_pilot.py sin matches de /home/, claves, secretos ni tokens; rutas relativas/tmp_path/tempfile, sin secretos hardcodeados. (Scan completo de agentes no ejecutado: verificacion acotada por instruccion expresa.)

## Bloqueantes
Ninguno en el alcance acotado verificado. Nota: gate/suite completa NO ejecutados en esta sesion por instruccion expresa del lider (agentes en paralelo en otros ficheros); quedan para el cierre (harness finish) del lider. Por eso mu.cert=0.85 y no pleno.

## No bloqueante
- El JSON commiteado es la corrida demo (5 pasos/zona, etiquetado is_demo/mode demo), no el piloto full de 30 pasos; la ruta --full queda cubierta por test_main_full_mode_is_not_demo.
- El GO es trivial bajo la contabilidad heredada (~7853 B/paso simulados vs 6 GB/zona); el md y el JSON lo declaran en limitaciones (no extrapola volumenes reales ERA5/producto).
- evaluate_verdict sobre tupla vacia daria go vacuo; run_pilot siempre produce las 3 zonas, sin impacto en los criterios.
