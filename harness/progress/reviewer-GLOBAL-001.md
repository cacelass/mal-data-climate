# reviewer · GLOBAL-001

- **Fecha:** 2026-10-23
- **Veredicto:** aprobado
- **Certeza:** 0.90

## Criterios de revision (rubrica R-1..R-7)

R-1: cumplido — los 4 criterios de aceptacion, uno a uno:
  1) Catalogo versionado y CLI: fichero nuevo `mal_data_climate/data/catalog/regions.v1.json` (catalog_version=1). `uv run python -m mal_data_climate.data.download --list-regions` -> EXIT=0 con "Regiones del catálogo (v1): ghana country GH bbox / gh-kumasi district GH polígono ... no oficial".
  2) Nada hardcodeado: `rg "-3\.5|11\.5"` solo aparece en el JSON del catalogo; base.py:136,139 `AOI_GHANA = get_region("ghana").aoi()` y `GRID_CHIRPS = get_region("ghana").grid()`. Mutacion (reintroducir `(-3.5, 4.5, 1.5, 11.5)` en base.py): `pytest tests/test_regions.py` -> **1 failed, 24 passed**, falla `test_el_codigo_no_dibuja_ninguna_region`.
  3) Recorte poligonal + manifest: `pytest tests/test_regions.py -v` -> PASSED `test_una_region_con_poligono_se_recorta_dejando_nodata_fuera`, `test_el_netcdf_se_recorta_con_la_geometria`, `test_la_cli_recorta_la_region_y_anota_el_manifest`, `test_el_manifest_registra_la_geometria_de_la_region` (assert region_id=gh-kumasi, catalog_version=1, geometry==poligono). Mutacion (no aplicar mascara: raster sin rasterize + NetCDF sin .where) -> **3 failed, 22 passed** (los tres tests de recorte). Fichero restaurado byte a byte (`cmp` OK).
  4) Ghana sin regresion: ejecutado -> `AOI_GHANA.bbox: (-3.5, 4.5, 1.5, 11.5) slug: ghana crs: EPSG:4326`; `GRID: res 0.05 n_rows 140 n_cols 100`; `lat[0..-1]: 11.475 4.525`, `lon[0..-1]: -3.475 1.475`; NetCDF real `ghana_chirps_monthly_1981_2024.nc -> {'time': 528, 'lat': 140, 'lon': 100}`. `test_ghana_no_cambia_bbox_ni_rejilla`, `test_las_coordenadas_de_la_rejilla_no_cambian`, `test_los_ficheros_de_ghana_siguen_llevando_su_prefijo`: PASSED. Ghana tiene geometry=null, la CLI no recorta el fichero descargado. Suite global: **188 passed, 6 deselected**.

R-2: cumplido — dos mutaciones ejecutadas sobre copia (restaurada y verificada con `cmp`): literal de bbox -> 1 failed; mascara poligonal desactivada -> 3 failed. Los tests muerden el cambio.

R-3: cumplido — `regions.py` es la unica fuente de AOI/Grid/Region y del cargador del catalogo; `download/base.py` solo re-exporta y construye desde `get_region`; el catalogo vive en `data/catalog/`. Un dueno por recurso; `harness` sigue siendo el unico que escribe backlog/progreso.

R-4: cumplido — diff acotado a `regions.py`, `catalog/regions.v1.json`, `download/base.py`, `download/cli.py`, `tests/test_regions.py` (+ `harness/*` gestionado por el arnes). Sin reformateos ni refactors ajenos. Observacion: `uv.lock` cambia 1 linea (version 0.1.1 -> 0.1.2, ya era 0.1.2 en pyproject/README: sincroniza un lock previamente obsoleto).

R-5: cumplido — no se introduce interfaz ni capa de abstraccion nueva: AOI/Grid/Region se mueven completos y se re-exportan. Observacion no bloqueante: helper `aoi_mask` (base.py:802) sin llamadas ni test.

R-6: cumplido — `secrets scan` devuelve hallazgos solo en fixtures preexistentes `agents/tests/test_redaction.py` y `agents/tests/test_secrets_agent.py`; ninguno en los ficheros nuevos/modificados de la feature. `init.sh`: "rutas absolutas 42 salidas sin rutas absolutas".

R-7: cumplido — todas las cifras de este informe salen de comandos ejecutados en esta sesion (pytest, init.sh, CLI, `harness gate`); no hay relaciones inventadas.

## Puerta
- `./init.sh` -> "ENTORNO LISTO · pytest 188 passed, 6 deselected, 13 warnings in 115.25s" (1 aviso: python3 3.13 vs 3.12 declarado).
- `uv run python -m agents --json run harness gate` -> `success: True`, `ready: true`, `errors: 0`, `warnings: 1`.

## Bloqueantes
Ninguno.

## No bloqueante
1. `aoi_mask` (base.py:802) es codigo muerto: no lo llama produccion ni los tests; duplica el rasterize de `clip_dataset_to_aoi`. Borrarlo o usarlo.
2. `jrc_gsw.py` mantiene `GSW_SLUG = "ghana"` y `GRID_CHIRPS` como default (fuera de alcance declarado): con `--region` distinta de Ghana los GeoTIFF se siguen llamando `ghana_gsw_*.tif` y pueden colisionar con el paquete de Ghana. Candidato a GLOBAL-003.
3. `pyproject.toml` sin `package-data` (fuera de alcance declarado): `regions.v1.json` no entraria en el wheel.
4. `touched_files` del backlog lista `mal_data_climate/utils/paths.py`, que no aparece modificado en el diff; corregir al cerrar.
5. `uv.lock` se toca incidentalmente (1 linea); confirmar que se incluye o se revierte antes del commit.
6. `review_package` marca `clip_dataset_to_aoi` con 67 lineas (umbral 60) y `main` con 109 (ya era larga); menor.
7. `_netcdf_mask` asume lat/lon con >=2 elementos (`lon[1]-lon[0]`): con rejilla de 1 punto lanza IndexError. Caso no cubierto por los criterios.
