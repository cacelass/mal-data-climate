# reviewer · HYDRO-004

- **Fecha:** 2026-12-15
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6) — HYDRO-004, revisión acotada pedida por el líder (sin suite completa ni gate)

R-1: cumplido — JSON real en disco data/processed/nasa_power_kumasi_2020.json: 59883 B, sha256 72f3f1f5a324d8430dfd0f54bea61fe4907e33f91257aff1d609c49275054f07 (coincide con doc); procedencia con URL point (6.75,-1.6), fecha 2026-12-15T22:36:13Z, 10 variables + GWET en model_variables, elevación 283,07 m; 366 días, 0 fill/None/NaN en las 12 variables; P anual recomputada 1790,07 mm. ET0 NASA recomputada vía penman_monteith_et0_from_nasa_power_series: media 3,2904 mm/d, anual 1204,3 mm, 366 finitos (coincide con doc 23-nasa-power.md); sesgo -0,2403 y RMSE 0,5875 documentados (aritmética del sesgo verificada; RMSE/corr no recomputados desde la serie Open-Meteo bruta en este alcance). Limitaciones MERRA-2 ~0,5°×0,625° y GWET=modelo no target escritas en doc §Limitaciones y §GWET.
R-2: cumplido — OMP_NUM_THREADS=1 pytest tests/test_nasa_power.py tests/test_hydrology.py tests/test_hydrology_real.py -q → 50 passed in 7.87s. Tests nasa_power cubren URL builders, parse fill -999→NaN, descarga mockeada con conteo/reintentos, ET0 vs función escalar existente, fallbacks, roundtrip procedencia, demo sin red y test de integración con skipif si falta el fichero real. Si se revierte nasa_power.py/hydrology añadido, los tests fallan por import/comportamiento.
R-3: cumplido — código nuevo en mal_data_climate/ml/nasa_power.py (dueño NASA POWER), adaptador ET0 aditivo al final de hydrology.py delegando en penman_monteith_et_mm existente (sin duplicar física); doc en docs/references/23-nasa-power.md; datos en data/processed (fuera de git).
R-4: cumplido — git diff --numstat hydrology.py = 100 insertions / 0 deletions (solo añadido aditivo antes de main(), firmas existentes intactas); resto = ficheros nuevos del alcance (nasa_power.py, test_nasa_power.py, 23-nasa-power.md) + entrada HYDRO-004 pending en featureslist.json (arnés/líder). Sin reformateos.
R-5: cumplido — sin interfaces con una sola implementación; parseo/descarga/ET0 directos. GWET solo etiquetado modelo (MODEL_VARIABLES, nota en provenance, línea demo "no observacion, no target", test asserts GWET en demo), nunca usado como target/observación en hydrology.
R-6: cumplido — grep en ficheros nuevos: sin secretos ni rutas absolutas (único "token" = palabra en docstring sobre NaN JSON); ruff limpio.

## Bloqueantes
(vacío)

## No bloqueante
- Revisión acotada por instrucción del líder: no se ejecutó gate ni suite completa; HYDRO-002/003 cubiertos solo vía test_hydrology.py + test_hydrology_real.py dentro de los 50.
- RMSE/corr ET0 se aceptan de la doc tras verificar media NASA y sesgo aritmético; no recomputados desde Open-Meteo bruto.
- featureslist.json modificado (HYDRO-004 pending) es del arnés, no del implementer.
- run_demo usa requests.get mockeado en tests; sin red en suite (grep: solo monkeypatch).
