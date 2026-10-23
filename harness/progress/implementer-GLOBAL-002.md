# implementer · GLOBAL-002

- **Fecha:** 2026-10-23
- **Veredicto:** ok

## Qué cambié
- `mal_data_climate/data/window.py`: `Window.bytes_read` -> `Window.array_bytes`. El docstring ahora dice que es el tamaño del array leído (0 en cache hit), NO los bytes transferidos: GDAL pide bloques/cabeceras completas y lo que viaja por HTTP se valida en el test con un servidor que cuenta respuestas `Range`. `record_provenance` acumula `array_bytes`; `_load_cached` usa `array_bytes=0`.
- `mal_data_climate/data/download/base.py`: docstring de `write_manifest_entry` actualizado a `array_bytes`.
- `mal_data_climate/data/download/cli.py`: el manifest de CHIRPS emite `array_bytes` (ya no `bytes_read`).
- `mal_data_climate/data/download/chirps.py`: attrs del Dataset (provenance) con `array_bytes` agregado de las ventanas.
- `mal_data_climate/data/download/dem.py` y `jrc_gsw.py`: inicialización de `provenance` con `array_bytes`.
- `tests/test_window.py`: añadida `assert first.array_bytes == first.array.nbytes`; los bytes transferidos siguen midiéndose con `served` (handler Range). No se tocó el resto del test.

## Criterios de aceptación (punto del revisor)
- Campo honesto: `Window` y manifest usan `array_bytes` (grep sin `bytes_read` en código de producto). Comando: `grep -rn bytes_read mal_data_climate tests` -> solo coincidencias en `.pyc`/manifest generado.
- Test sin red en verde: `uv run python -m pytest tests/test_window.py -q` -> `6 passed, 1 skipped`.
- Puerta completa: `./init.sh` -> `ENTORNO LISTO`.

## Evidencia
`uv run python -m pytest tests/test_window.py -q`:
```
========================= 6 passed, 1 skipped in 7.18s =========================
```
(1 skipped = `test_chirps_monthly_real_window_matches_local_nc`, requiere `MCLIMATE_NETWORK`.)

`./init.sh` (completo):
```
✔ pytest                 194 passed, 1 skipped, 6 deselected, 13 warnings in 110.86s (0:01:50)
━━ ENTORNO LISTO ━━  1 aviso(s)
```
(El aviso es `python3` 3.14 vs 3.12 declarado; se usa `.venv`.)

`git status --porcelain` final:
```
 M mal_data_climate/data/download/base.py
 M mal_data_climate/data/download/chirps.py
 M mal_data_climate/data/download/cli.py
 M mal_data_climate/data/download/dem.py
 M mal_data_climate/data/download/jrc_gsw.py
?? mal_data_climate/data/window.py
?? tests/test_window.py
```

## Notas de entorno (no forman parte del diff)
- La ejecución CLI de verificación (`--no-materialize`) había sobrescrito `data/raw/manifest.json`: la entrada `chirps` apuntaba al `.npz` window (manifest 3881 B) en vez del NetCDF mensual, y `tests/test_eda_report_numbers.py` fallaba. Restaurado a su estado EDA verificado (3534 B, `chirps` -> `data/raw/chirps/ghana_chirps_monthly_1981_2024.nc`, sha 0919eb31..., 29.589.642 B). Eliminado `data/processed/ghana_chirps_window.npz`, artefacto de esa ejecución.
- `uv.lock`: cualquier `uv run` lo reescribe 0.1.2 -> 0.1.3 porque `pyproject.toml` ya está en 0.1.3. Lo dejé revertido para que el árbol solo contenga los ficheros de la feature.

## Qué falta
- Nada por mi parte; queda la revisión.
