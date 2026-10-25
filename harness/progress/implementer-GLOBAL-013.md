# implementer · GLOBAL-013

- **Fecha:** 2026-10-25
- **Veredicto:** ok

## Qué cambié
- `mal_data_climate/data/download/base.py`: `download_file` cierra con `replace_file(partial, destination, force=force)` en vez de `os.replace`; `BudgetExceededError` se relanza sin reintentar. `write_mosaic` (la materialización real de DEM/GSW, que no pasan por `download_file`) también cierra con `replace_file` y acepta `force`.
- `mal_data_climate/data/download/dem.py`: pasa `force=force` a `write_mosaic` (ya tenía el parámetro).
- `mal_data_climate/data/download/jrc_gsw.py`: pasa `force=force` a `write_mosaic` (ya tenía el parámetro).
- `mal_data_climate/data/download/enso.py`: sin cambios, ya propagaba `force` a `download_file`.
- `tests/test_budget.py`: 3 tests nuevos de `download_file` (rechazo sin destino ni `.part` y sin reintento, `force=True`, caso normal y no re-descarga).

## Criterios de aceptación
3. "Toda descarga y la caché tienen tope de 10 GB y superarlo exige --force": `test_download_file_rechaza_si_no_cabe_y_no_deja_destino_ni_part`, `test_download_file_con_force_materializa_aunque_no_quepa`; `test_download_file_bajo_el_tope_materializa_y_no_redescarga` demuestra que el comportamiento por defecto no cambia.
6. "Un test demuestra que una descarga que excede el tope se rechaza sin escribir nada": mismo test, comprueba `not destino.exists()` y `not *.part.exists()`, y que solo hubo 1 llamada HTTP (sin reintentos).

## Evidencia
`uv run pytest tests/test_budget.py -q -v` -> 17 passed:
- test_download_file_rechaza_si_no_cabe_y_no_deja_destino_ni_part PASSED
- test_download_file_con_force_materializa_aunque_no_quepa PASSED
- test_download_file_bajo_el_tope_materializa_y_no_redescarga PASSED

`uv run pytest tests/ -q` final:
==== 199 passed, 30 skipped, 6 deselected, 13 warnings in 98.14s (0:01:38) ====

Demostración del error:
BudgetExceededError: presupuesto de datos superado: actual 6 B, entrante 5 B, limite 10 B en /tmp/tmp7m24qj4q. Libera espacio con `make data-purge` o repite con `--force`.
destino existe: False
.part existe: False

`./init.sh`: ENTORNO LISTO — 199 passed, 30 skipped, 6 deselected; presupuesto total 3.53 KB / 10.00 GB.

`make lint`: ruff check OK; `ruff format --check` falla en 14 ficheros preexistentes fuera de esta feature (no se tocaron; no se ejecutó `make format`).
`make typecheck`: los 5 ficheros de esta ronda pasan `mypy --strict`; la suite global mantiene 23 errores preexistentes en `features/build_features.py`, `models/train_model.py` y `visualization/visualize.py`.

## Qué falta
- `make lint`/`make typecheck` globalmente en rojo por deuda previa fuera de GLOBAL-013. No se reformateó ni tipó código ajeno.
- Revisar si el reviewer quiere un test específico de `write_mosaic`; no se añadió porque el contrato de esta ronda pedía tests de `download_file`.
