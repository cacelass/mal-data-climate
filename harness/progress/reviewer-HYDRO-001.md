# reviewer · HYDRO-001

- **Fecha:** 2026-12-14
- **Veredicto:** rechazado
- **Certeza:** 0.95

## Criterios (rúbrica R-1..R-6)
R-1: no cumplido — Criterios literales 1-4 NO cumplidos frente a datos reales: verificado en data/ que SoilGrids no existe (sin ficheros de suelo), GSW declarado en data/raw/manifest.json pero data/raw/jrc_gsw/ghana_gsw_occurrence.tif inexistente, sin ET de producto (MOD16/ERA5-Land/GLEAM) ni FLUXNET. El código implementa como estructura ejecutable balance ΔV=Pdirecta+escorrentia-ET-I-Q, Green-Ampt, SCS-CN/coeficiente, Hargreaves/Penman-Monteith, calibración por rejilla, persistencia y Monte Carlo determinista; la calibración/demo usan recuperación sintética en modelo perfecto (RMSE 0 sintético), no validación real. Criterio 5 (MC parámetros+forcing reportado) y 6 (docs/references/07-hidrologia.md con assumptions/limitaciones) sí están implementados, pero no compensan 1-4.
R-2: cumplido — tests/test_hydrology.py (24 passed en revisión acotada) importa mal_data_climate.ml.hydrology y fallaría si se revierte el fichero; incluye cierre de balance paso a paso, recuperación sintética de calibración y determinismo MC. Verificación propia: cierre máximo 5.77e-15 m3, MC misma semilla idéntico.
R-3: cumplido — código autocontenido en mal_data_climate/ml/hydrology.py, sin tocar otros módulos; un dueño por recurso respetado.
R-4: cumplido — diff acotado a 3 ficheros nuevos: mal_data_climate/ml/hydrology.py, tests/test_hydrology.py, docs/references/07-hidrologia.md (git status acotado). Sin reformateos ajenos.
R-5: cumplido — funciones/dataclasses concretas; sin interfaz anticipada con una sola implementación ni loader especulativo.
R-6: cumplido — sin secretos ni rutas absolutas en los 3 ficheros (grep sin coincidencias); el scan global de secrets solo devuelve fixtures falsos preexistentes en agents/tests, ajenos a HYDRO-001.

## Evidencia ejecutada (acotada, sin gate completo por instrucción de la tarea)
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_hydrology.py -q -> 24 passed
uv run ruff check mal_data_climate/ml/hydrology.py tests/test_hydrology.py -> All checks passed!
uv run mypy --strict mal_data_climate/ml/hydrology.py -> Success: no issues found in 1 source file
Demo/doc etiquetan sintético: DEMO SINTÉTICA / ESTO NO ES VALIDACIÓN.

## Bloqueantes
1. Descargar/procesar/alinear SoilGrids a grid CHIRPS (o retirar el criterio del contrato mediante cambio de alcance aprobado explícitamente).
2. Integrar ET de producto real (MOD16/ERA5-Land/GLEAM) y validar contra FLUXNET si disponible, o reformular el criterio.
3. Obtener persistencia observada real (GSW con fichero presente, altimetría o in-situ) y calibrar contra ella — no recuperación sintética.
4. Reportar en caso de validación real (fuera de muestra) RMSE < 3 días y bias < 1 día de persistencia predicha vs observada.

## No bloqueante
La implementación ejecutable y el etiquetado honesto de datos sintéticos son sólidos; el rechazo es por brecha de datos/validación literal, no por calidad del código. Cuando existan datos reales, reevaluar con calibración/validación contra observaciones.
