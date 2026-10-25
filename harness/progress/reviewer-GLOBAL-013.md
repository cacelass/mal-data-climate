# reviewer · GLOBAL-013

- **Fecha:** 2026-10-25
- **Veredicto:** aprobado
- **Certeza:** 0.95

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — evidencia: git check-ignore -v para data/test.bin/.zarr/.txt/.tif (todos capturados por `.gitignore:56:data/**` con excepción para directorios/.gitkeep). init.sh ejecuta `python -m mal_data_climate.data.budget` en paso 4c y falla si supera 10 GB con mensaje con tamaño real. 
R-2: cumplido — evidencia: `git ls-files data/` devuelve vacío (0). Tests de git en tests/test_budget.py (test_ningun_fichero_de_data_versionado) pasan.
R-3: cumplido — evidencia: `mal_data_climate/data/budget.py` define `DATA_BUDGET_GB=10.0`, `BudgetExceededError`, `require_capacity`, `replace_file`, `dir_size`, `budget_status`, `purge_data_files`. Guard integrado: `mal_data_climate/data/download/chirps.py` pasa `force` a `replace_file`/`CachedZarrReader` y usa `replace_file` para materializar; `mal_data_climate/data/download/base.py` usa `replace_file` en `download_file`/`write_mosaic`/`clip_netcdf_to_aoi` y propaga `force` (no reintenta en `BudgetExceededError`); `mal_data_climate/data/download/cli.py` usa `require_capacity` y pasa `force` a todas las rutas de materialización/clip/mosaico/ENSO/descargas.
R-4: cumplido — evidencia: Diff acotado a los ficheros reclamados (.gitignore, init.sh, Makefile, mal_data_climate/data/budget.py nuevo, tests/test_budget.py nuevo, mal_data_climate/data/window.py y mal_data_climate/data/download/{cli,chirps,base,dem,jrc_gsw,enso}.py). No se aprecia reformateo masivo; lint/typecheck globales rojos preexistentes tal como se indica.
R-5: cumplido — evidencia: `replace_file` centraliza chequeo atómico con borrado de .tmp/.part si excede; no hay abstracciones anticipadas injustificadas. Todo usado por los caminos existentes.
R-6: cumplido — evidencia: No hay secretos/rutas absolutas nuevos; el propio gate muestra "rutas absolutas: 42 salidas sin rutas absolutas". `uv run python -m agents --json run secrets scan` no arrojó incidencias relacionadas con la feature (gate verde).

## Verificaciones ejecutadas
- `git check-ignore -v` data/test.bin/.zarr/.txt/.tif → capturados por `.gitignore:56:data/**` (!data/**/ y !data/**/.gitkeep).
- `git ls-files data/` → vacío.
- `uv run pytest tests/test_budget.py -q` → 17 passed.
- `uv run pytest tests/ -q` → 199 passed, 30 skipped, 6 deselected (skips esperados por falta de crudos tras data-purge según contexto; re-habilitables con make data-download).
- `uv run python -m agents --json run harness gate` → success true, presupuesto datos OK.

## Hallazgos
- data/ ignorado con regla única (data/**) + excepciones para directorios/.gitkeep. Correcto.
- `budget.replace_file` borra el temporal si no cabe y no escribe destino; `download_file` escribe a `.part` y borra también en caso de exceso (test verifica que no deja destino ni `.part`). Correcto.
- `make data-purge` usa `budget.purge_data_files` conservando `data/raw/manifest.json` y no toca `mal_data_climate/data/catalog/` (test pasa). 
- `init.sh` chequea presupuesto, no rompe `--quick`/`--json` (lógica condicional por `$PY`, salida estructurada).
- `--force` propagado en todos los caminos de materialización (chirps/base/cli/dem/jrc_gsw/enso). 

## Bloqueantes
(none)

## No bloqueante
- La suite global muestra 30 skips tras `make data-purge` (tests EDA que dependen de datos reales). Es comportamiento esperado y documentado en el contexto; no es regresión. Recomendado ejecutar `make data-download` para revalidar cobertura completa si se desea, pero no bloquea la aprobación.
