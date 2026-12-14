# reviewer · VAL-001

- **Fecha:** 2026-12-14
- **Veredicto:** rechazado
- **Certeza:** 0.95

## Criterios (rúbrica R-1..R-6)
R-1: no cumplido — Pipeline funcional SÍ (criterios 2-7 en sintético y anti-fuga verificados), pero literal NO: (1) dataset real CHIRPS+ERA5+ENSO+DEM+GSW 2000-2024 NO construido en disco: data/raw/manifest.json declara 6 ficheros (oni.csv, nina34.csv, gsw.tif, dem.tif, chirps .nc, chirps_daily .nc) y los 6 faltan; ERA5 ni aparece en el manifest; solo hay caché data/raw/chirps/.cache/*.npy 1981_01..2018_03 (442 ficheros, huecos 2014_07,2015_09,2016_07,2016_12,2018_02 y todo 2018_04-2024) y data/processed/ghana_cells.synthetic.parquet. (5) skill>0 solo demostrado sobre sintético (media por horizonte 1,3,6,24 >0; 12 ~0), no sobre real. (8) models/baseline_metrics_real.json dice source="synthetic_fixture", no "real" (test lo exige). Backlog además pide train 2000-2018/eval 2019-2024: el JSON usa orígenes expanding desde 2010-01.
R-2: cumplido — tests/test_walk_forward.py 15 passed (OMP=1 uv run pytest tests/test_walk_forward.py -q); test anti-fuga perturba >=origin y exige mu/sigma invariantes, CRPS exacto, skill, bootstrap determinista y source!=real: revertir/fugar rompería tests.
R-3: cumplido — código en mal_data_climate/evaluation/ (walk_forward genérico sin fuente; hindcast.run_hindcast(fechas, precip_por_bioma, enso)); import perezoso en __init__; JSON generado por run_demo, sin tocar backlog/progress a mano en el alcance VAL.
R-4: cumplido (en alcance VAL) — solo evaluation/__init__.py, walk_forward.py, hindcast.py, tests/test_walk_forward.py, models/baseline_metrics_real.json son de VAL-001; el resto del árbol sucio es de agentes paralelos, no atribuible aquí. Sin reformateos ajenos.
R-5: cumplido — sin interfaz anticipada con una sola implementación; run_hindcast es la interfaz real-ejecutable. No bloqueante: crps_ensemble/persistence_forecast quedan exportados sin uso en el pipeline principal.
R-6: cumplido (acotado) — grep en los 5 ficheros VAL: sin secretos ni rutas absolutas hardcodeadas (hindcast usa Path(__file__).parents[2] dinámico); ruff limpio; mypy --strict evaluation/ limpio.

## Bloqueantes
1. Criterio 1 literal: no hay dataset real 2000-2024 en disco (ver R-1).
2. Criterio 8 literal: source="synthetic_fixture" != "real".
3. Criterio 5 solo vale para la fixture sintética; en real está sin demostrar.
Qué haría falta para aprobar: restaurar/descargar los ficheros del manifest (CHIRPS mensual completo 2000-2024 rellenando caché —incl. 2019-2024 y huecos—, ONI real data/raw/enso/oni.csv, y DEM/GSW o máscaras de bioma con procedencia; registrar ERA5 o enmendar el criterio con el humano), construir precip mensual por bioma + ENSO alineado sin NaN, ejecutar run_hindcast(fechas, precip_por_bioma, enso_real), regenerar models/baseline_metrics_real.json con source:"real" + hashes de entradas reales, y re-verificar 2-7 (skill>0 en >=2 horizontes sobre real; split literal 2000-2018/2019-2024 o enmienda explícita del backlog). Alternativa: re-scopar VAL-001 a pipeline+fixture y abrir feature separada de datos reales.

## No bloqueante
PIT: histograma presente (counts suman 795) con forma ligeramente en U; sin test formal de uniformidad. Cobertura pytest acotada: hindcast 85%, walk_forward 76%. Este verdict NO corrige código: el pipeline anti-fuga/CRPS/bootstrap es sólido y reutilizable tal cual con datos reales.
