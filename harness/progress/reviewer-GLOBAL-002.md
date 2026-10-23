# reviewer · GLOBAL-002

- **Fecha:** 2026-10-23
- **Veredicto:** aprobado
- **Certeza:** 0.90

# reviewer · GLOBAL-002 (re-revisión tras correcciones)

`harness gate` ejecutado en esta sesión: success=true, pytest 194 passed, 1 skipped, 6 deselected.

## Criterios (rúbrica)
R-1: cumplido — los 4 acceptance_criteria, probados ejecutando:
  1) Funciones de ventana existen para CHIRPS mensual/diario (`load_chirps_monthly_window`, `load_chirps_daily_window`), DEM (`load_dem_window`, `load_dem_grid`) y GSW (`load_gsw_window`, `load_gsw_grid`) sobre `read_cog_window`.
  2) Mismo valor que local, celda a celda: test real con red `7 passed` (incluye `test_chirps_monthly_real_window_matches_local_nc` y `test_equal_offline_and_real_dem_via_local_server`). Verificación extra con cache fresca: `attrs cache_hit=False`, `array_bytes=56000`, shapes (140,100)==(140,100), `np.array_equal(..., equal_nan=True)=True`, `maxabsdiff=0.0`.
  3) No descarga completa: `RangeHandler` sirve 206 con `Content-Length` y suma los bytes del cuerpo; el test de 4000x4000 con ventana 100x100 pasa `bytes_first < file_size*0.10` y `bytes_first < first.array.nbytes*5`.
  4) Cache externa e idempotente: `test_window_cache_respects_external_cache_dir_and_is_idempotent` (2ª lectura `bytes_second == 0`, arrays iguales) y `test_cache_dir_inside_repo_raises_valueerror` (`ValueError` con `paths.PROJECT_DIR/cache`).
R-2: cumplido — `tests/test_window.py` (nuevo) importa y ejercita `read_cog_window`, `load_*_window/grid`, `resolve_cache_dir`; revertir el diff deja esos símbolos inexistentes (collection error). Además `assert first.array_bytes == first.array.nbytes` falla si se revierte a bytes transferidos.
R-3: cumplido — `mal_data_climate/data/window.py` es el único dueño de lectura/cache de ventanas; los módulos de descarga orquestan y `base.py` conserva helpers de bbox/window; el manifest se escribe vía `write_manifest_entry`. Sin duplicar el recurso cache.
R-4: cumplido — `git status --porcelain` final: solo base.py, chirps.py, cli.py, dem.py, jrc_gsw.py, `?? window.py`, `?? tests/test_window.py` y el informe del implementer. `git diff --stat`: 5 ficheros, +436/-6. Sin reformateos ajenos (la ronda anterior quedó revertida). `uv.lock` apareció por `uv run` sobre un lock ya desincronizado en HEAD (pyproject 0.1.3 vs lock 0.1.2); restaurado, no es cambio del implementer.
R-5: cumplido — sin interfaces de una sola implementación: `read_cog_window` es genérico y lo usan los tres productos; `window_to_grid` tiene dos agregaciones reales (mean DEM, max GSW). Única observación: `_aoi_grid` duplicado en dem.py y jrc_gsw.py (P2, no bloqueante).
R-6: cumplido — `secrets scan`: hallazgos solo en `agents/tests/test_secrets_agent.py` y `test_redaction.py` (fixtures preexistentes, fuera del diff). Gate: “42 salidas sin rutas absolutas”. Sin secretos ni rutas absolutas en los ficheros nuevos/modificados.
R-7: cumplido — las cifras de provenance salen de ejecución: `array_bytes=56000` (=140*100*4), `window=[[3529,769,100,140]]`, `maxabsdiff=0.0`; no hay cifras escritas a mano en el entregable.

## Criterio 6 (CLI --no-materialize) verificado por mí
`uv run python -m mal_data_climate.data.download --dataset chirps --years 2024 --months 6 --no-materialize` → exit 0.
- md5 del `.nc` antes/después: `9f8b5164fa9303ff6a2250d89f1143b1` (sin cambios).
- Genera `data/processed/ghana_chirps_window.npz` (keys precip/time/lat/lon/bbox, precip (1,140,100) float32).
- Manifest registra: `mode="window"`, `hrefs=[...chirps-v2.0.2024.06.cog]`, `window=[[3529,769,100,140]]`, `array_bytes=0`, `cache_hit=true` (coherente: cache hit ⇒ 0 bytes de array).
- Árbol restaurado: `.npz` borrado y `manifest.json` restaurado a md5 `b3c05e1a7a230fc4cafd5b2d5e0bd8df`.

## Bloqueantes
Ninguno.

## No bloqueante
- `_aoi_grid` duplicado en dem.py/jrc_gsw.py (review P2).
- El `.npz` de cache guarda `href` con query SAS (la clave de cache y el manifest sí la eliminan; el fichero vive fuera del repo). Convendría guardar `_without_query(href)` también en el cache.
- `uv.lock` estaba desincronizado en HEAD (0.1.2 vs pyproject 0.1.3); cualquier `uv run` lo reescribe. No atribuible a la feature.
- El test real de CHIRPS usa la cache por defecto; lo verifiqué con cache fresca (`cache_hit=False`) para descartar falso positivo.
