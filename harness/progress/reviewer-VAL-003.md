# reviewer · VAL-003

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — VAL-003 criterio a criterio, evidencia ejecutada por mí en verificación acotada según instrucción (sin gate/suite completa por HYDRO-001 en paralelo):
(1) Sí — JSON source=real; precipitación CHIRPS caché .npy 2000-01..2018-03 con 214 hashes recomputados por mí: 214/214 coinciden, 0 ausentes; ONI real NOAA en data/raw/enso/oni.csv (existe, fuera de git por data/**), sha256 60a5a43c4b837549e5ceb7308468f461a93384e4d95cb6cad5f976dac90eaf7c coincide con provenance.enso.csv_sha256.
(2) Sí — train_eval: train<origin estricto (first_origin 2010-01-01, last_target 2018-03-01); LOCF solo-pasado en código (rellena con el último observado, NaN inicial es error); gaps documentados: 5 meses ausentes (2014-07, 2015-09, 2016-07, 2016-12, 2018-02), emitidos 390, scored 354, dropped_imputed 36, con regla objetivo/predictor imputado excluido.
(3) Sí — horizontes 1,3,6,12,24; by_biome_horizon 15 entradas (12 negativas), por estación 30 (17 negativas), todas con ci_low/ci_high de block bootstrap (n_boot=200); overall skill -0.05319018600775949 recomputado = 1-18.4646/17.5321, IC95 [-0.0922,-0.0079]. Negativos reportados tal cual, sin maquillar.
(4) Sí — PIT 10 bins presente, counts suman 354 (= n overall).
(5) Sí — procedencia completa en el JSON: huecos, URL ONI https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt (is_real=true, 922 filas), intento 2019-2024 failed con RasterioIOError HTTP 404 del loader download_chirps_monthly.
(6) Sí — decisión de gate registrada en harness/featureslist.json VAL-003 (título, descripción y criterio 6: con S global -0,053 < 0.05 se degrada a climatología para activación mensual hasta que EANI/SEAS5-BCSD demuestren S>0), coherente con overall.skill=-0.0532 del JSON y el gate pre-registrado de references/00-objetivo.md. Es la enmienda (a) prescrita en reviewer-VAL-001.
R-2: cumplido — OMP_NUM_THREADS=1 uv run pytest tests/test_walk_forward.py tests/test_hindcast_real.py -q -> 29 passed in 4.54s (incluye regresión VAL-002, LOCF solo-pasado, filter_imputed_cases, etiqueta real vs real_partial, caché real 2000-2018); revertir real_data.py/rebuild_result rompe imports y tests.
R-3: cumplido — código donde le toca: mal_data_climate/evaluation/real_data.py nuevo y rebuild_result en hindcast.py junto a la lógica de skill/PIT; JSON en models/; ONI en data/raw/enso/. Backlog y progreso solo vía harness.
R-4: cumplido — diff VAL acotado: hindcast.py +19 líneas solo rebuild_result (más __all__), real_data.py nuevo, tests/test_hindcast_real.py nuevo, models/baseline_metrics_real.json regenerado, alta de VAL-003 en featureslist.json (enmienda del líder). El resto del árbol sucio es trabajo paralelo ajeno (HYDRO-001), no atribuible a VAL-003 ni tocado por mí.
R-5: cumplido — rebuild_result tiene un uso real (filter_imputed_cases); sin interfaz ni abstracción anticipada con una sola implementación.
R-6: cumplido (acotado) — sin secretos ni rutas absolutas en los ficheros VAL (grep /home/, password, api_key, secret, token: 0 hallazgos; csv_path relativo en el JSON); uv run ruff check -> All checks passed; uv run mypy --strict mal_data_climate/evaluation/ -> Success, 4 ficheros. El escaneo global de secretos y el gate completo no se ejecutaron por la verificación acotada ordenada.

## Bloqueantes
(vacío) Ninguno. VAL-003 cierra el trabajo real ejecutado y reportado; VAL-001 permanece blocked hasta DATA-011 y este veredicto no la cierra.

## No bloqueante
- La decisión de gate no tiene campo propio (p. ej. gate_decision) dentro de baseline_metrics_real.json: vive en la enmienda VAL-003 del backlog junto al overall.skill=-0.0532. Recomiendo que el líder la replique en harness finish --decisions al cerrar, como prescribió reviewer-VAL-001 (registrar la decisión al cerrar).
- config.end=2024-12-31 (default de HindcastConfig) frente a date_end=2018-03-01 realmente ejecutado: confuso, aunque note y train_eval declaran el rango real.
- Verificación acotada por instrucción expresa (sin harness gate ni suite completa; HYDRO-001 en paralelo en otros ficheros): por eso μ.cert=0.90 y no mayor.
