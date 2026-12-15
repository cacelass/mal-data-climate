# reviewer · OBS-001

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.70

## Criterios (rúbrica R-1..R-6)
R-1: cumplido EN ALCANCE CAPACIDAD IMPLEMENTADA (no como lectura S1 real) — OMP_NUM_THREADS=1 pytest tests/test_s1_observations.py -q => 12 passed in 0.79s; ruff check => All checks passed; mypy --strict => Success. Verificado por ejecucion dirigida: cobertura<0.5 (3/10 validos) => n_valid=2, pase ausente no cuenta como seco ni rompe racha (1 activacion, persistencia 13d cota inferior); hueco 40d>32 => 2 rachas (find_wet_runs durations [1,1]); below_detection aun con agua sintetica => onset/persistencia/n_act/wet_fraction=None, proxy=below_detection; matriz: denominador solo comparables (below_detection y sin-GSW fuera de tasas; test overall n_comparable=4/5, agreement_rate=0.5). SALVEDAD EXPLICITA: la lectura real NO se hizo (401 literal doc 21-obs-s1.md:123-130 y docstring modulo:58-66; OPERA DSWx-S1 sin credenciales Earthdata, Dynamic World via GEE, 0 credenciales). Lo entregado cumple como pipeline/capacidad sobre fixture sintetica etiquetada + lector COG inyectable (make_cog_series_reader, opener falso en tests, rasterio perezoso) listo para token; NO cumple ni autoriza afirmar indicadores desde Sentinel-1 real validados. Si el cierre pretende capa real, exige re-review tras lectura real con token o enmienda formal de alcance tipo spike DATA-010.
R-2: cumplido — tests/test_s1_observations.py contiene tests que fallan si se revierte la mecanica: test_missing_pass_does_not_break_but_long_gap_does (ausente vs hueco>32d), test_fraction_threshold_and_valid_coverage_gate_missing (cobertura<0.5 => None), test_below_detection_by_area_and_by_width_never_invented (None), test_proxy_agreement_categories_and_per_biome_rates (denominador comparables). 12 passed en esta sesion.
R-3: cumplido — codigo en mal_data_climate/ml/s1_observations.py (un dueno, junto a la capa ml), tests y doc de referencia propios; no modifica terrain_derived/hydrology (los cambios en hydrology.py del workspace son de HYDRO-001 en paralelo, no de OBS-001).
R-4: cumplido — alcance OBS-001 acotado a 3 ficheros nuevos: mal_data_climate/ml/s1_observations.py, tests/test_s1_observations.py, docs/references/21-obs-s1.md (git status: untracked, sin diff tracked atribuible a OBS-001). Sin gate ni suite completa por instruccion del lider (paralelismo); veredicto limitado a la verificacion acotada.
R-5: cumplido — sin jerarquia de interfaces anticipada; el lector inyectable (Callable/opener) esta justificado por el bloqueante real de credenciales y se ejercita con opener falso; classify_water_band es mapeo puro sin hardcodear ATBD.
R-6: cumplido — sin secretos ni rutas absolutas en el modulo (grep sin hits de /home, password, token=, api_key); URLs de test son example.invalid. No se ejecuto secrets scan por alcance acotado del lider.

## Bloqueantes
Ninguno para el alcance capacidad implementada. Bloqueante para afirmar capa S1 REAL (fuera de este veredicto): token Earthdata/GEE + corrida real que reporte cobertura y % below_detection reales.

## No bloqueante
- Secado: solo expuesto como WetRun.last_wet_date via find_wet_runs; ObservationRecord no lleva last_wet/drying por depresion. Conveniente anadirlo antes de la corrida real.
- Racha >=7-14d: se reporta max_persistence_days (cota inferior); n_activations cuenta rachas de cualquier duracion (incl. 1d). Derivable el umbral >=7/14 sobre la maxima, pero un conteo de activaciones persistentes >=7d explicito evitaria mal uso como target.
- Criterio 4 (uso como target de calibracion/validacion): documentado implicitamente (definiciones + censura/exclusiones en Limitaciones), sin una seccion de protocolo explicita (etiquetado, excluir below_detection, ausente=desconocido). Recomendado explicitar antes de uso real.
- % bajo minimo detectable y cobertura: reportables por registro (n_valid_observations) y conteos (n_below_detection/n_total); sin campo % agregado en el informe de desacuerdo.
