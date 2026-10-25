# implementer · CLIMATE-001

- **Fecha:** 2026-10-25
- **Veredicto:** ok

## Qué cambié
- mal_data_climate/data/analog.py (nuevo): `enso_phase`, `select_analog_years`, `sample_analog_ensemble`, `compute_quantiles`, `regional_quantiles`, `get_ensemble_stats`. El ensemble se indexa por año, nunca por celda: cada miembro es el campo entero de un año histórico.
- tests/test_analog.py (nuevo): 6 tests sintéticos offline que cubren los 3 criterios y los cuantiles/agregado regional.
- docs/knowledge/01-coherencia-espacial.md (nuevo): decisión de arquitectura, fórmulas de varianza regional, uso, evidencia real, trade-offs y modos de fallo.
- mal_data_climate/data/download/cli.py: sin cambios. El módulo es una librería y ningún criterio pide una opción CLI; no se toca para no romper opciones existentes.

## Criterios de aceptación
1. Muestreo MC con años-analog completos: `tests/test_analog.py::test_cada_miembro_es_un_ano_completo_del_historico` comprueba que cada miembro coincide exactamente (distancia 0) con un año real y que un muestreo independiente por celda no coincide con ninguno. Evidencia real: ensemble mensual (100, 12, 140, 100) a partir de year_fields (44, 12, 140, 100).
2. Correlación espacial de ENSO preservada: `test_las_trayectorias_preservan_la_correlacion_espacial` exige correlación media entre vecinos > 0.8 en años-analog y |correlación| < 0.15 en muestreo independiente. Con CHIRPS real: 0.986 vs -0.000.
3. P10-P90 regional >= individual: `test_el_p10_p90_regional_no_es_menor_que_el_individual` exige ancho por años-analog > 10x el individual con 14.000 celdas. Con CHIRPS real (máscara 12.491 celdas, 1.000 miembros): años-analog P10=1020.9 / P50=1148.6 / P90=1295.1, ancho 274.1 mm/año; independiente P10=1176.4 / P50=1178.3 / P90=1180.1, ancho 3.7 mm/año; ratio 73.7x.
4. Documentación: docs/knowledge/01-coherencia-espacial.md explica el problema (mapas incoherentes y varianza cancelada), la fórmula Var(e_t)+Var(eps)/n frente a Var(eps)/n, la selección por fase ENSO/ONI, el uso de la API, la evidencia y los límites.

## Evidencia
Shapes reales:
- CHIRPS precip: (528, 140, 100) float32 -> year_fields: (44, 12, 140, 100)
- ensemble mensual demo: (100, 12, 140, 100) float32
- cuantiles por celda: (3, 12, 140, 100)
- agregado anual flatten: (44, 14000); ensemble anual demo: (1000, 14000)
- regional_quantiles: (3,); máscara regional: 12491 celdas

Demo numérica real (CHIRPS 1981-2024, objetivo 2023, 20 años-analog, 1000 miembros):
regional anos-analog  P10=1020.9 P50=1148.6 P90=1295.1  ancho=274.1 mm/ano
regional independiente P10=1176.4 P50=1178.3 P90=1180.1  ancho=3.7 mm/ano
ratio de anchos: 73.7
vecinos correlacion anos-analog: 0.986
vecinos correlacion independiente: -0.000

Tests:
`uv run pytest tests/test_analog.py -q` -> `6 passed in 4.12s`
`uv run pytest tests/ -q` -> `211 passed, 1 skipped, 6 deselected, 13 warnings in 139.21s (0:02:19)`
`./init.sh` -> `pytest 211 passed, 1 skipped, 6 deselected, 13 warnings in 257.20s` y `━━ ENTORNO LISTO ━━ 1 aviso(s)`

Mis ficheros pasan lint/typecheck:
`uv run ruff check mal_data_climate/data/analog.py tests/test_analog.py` -> `All checks passed!`
`uv run ruff format --check mal_data_climate/data/analog.py tests/test_analog.py` -> `2 files already formatted`
`uv run mypy --strict mal_data_climate/data/analog.py tests/test_analog.py` -> `Success: no issues found in 2 source files`

`make lint` falla por 14 ficheros preexistentes sin reformatear (make_dataset.py, build_features.py, predict_model.py, train_model.py, visualize.py, paths.py, conftest.py y tests antiguos). No los toco: la restricción de la feature prohíbe reformatear el repo.
`make typecheck` falla por 23 errores preexistentes en build_features.py, train_model.py y visualize.py. Ninguno está en mis ficheros; mis dos ficheros pasan mypy strict.

## Qué falta
- Nada de los 4 criterios.
- `make lint` y `make typecheck` siguen rojos por deuda preexistente fuera del alcance de CLIMATE-001; arreglarlo requiere tocar/reformatear ficheros no reclamados y está prohibido por la feature. La puerta real `./init.sh` está en verde.
