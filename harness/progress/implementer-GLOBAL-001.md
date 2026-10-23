# implementer · GLOBAL-001

- **Fecha:** 2026-10-22
- **Veredicto:** ok

## Qué cambié

- `mal_data_climate/data/regions.py` (nuevo): el catálogo de regiones como módulo. `BBox`, `AOI` (con `geometry` opcional; con polígono el bbox se deriva de él), `Grid`, `Region` (`aoi()`, `grid()`), `load_catalog`, `catalog_version`, `list_regions`, `get_region` (KeyError con los ids que hay) y `geometry_bbox`.
- `mal_data_climate/data/catalog/regions.v1.json` (nuevo): catálogo versionado (`catalog_version: 1`, `updated: 2026-10-22`) con Ghana (nivel `country`) y `gh-kumasi` (nivel `district`, polígono de 5 vértices y `geometry_note`: "geometría simplificada, no oficial"). El bbox es siempre la caja que envuelve la geometría.
- `mal_data_climate/data/download/base.py`: `AOI`, `BBox` y `Grid` ya no se definen aquí, se re-exportan de `regions.py` (misma clase, misma API: `from ...base import AOI` sigue valiendo). `AOI_GHANA` y `GRID_CHIRPS` se construyen con `get_region("ghana")`. Nuevos helpers `aoi_mask`, `clip_dataset_to_aoi` (ventana + máscara del polígono) y `clip_netcdf_to_aoi` (NaN fuera del polígono). `write_manifest_entry` acepta `region=` y registra `region_id`, `catalog_version` y `geometry`; nuevo `annotate_manifest_region` para las entradas que ya escribió el módulo de descarga.
- `mal_data_climate/data/download/cli.py`: `--list-regions` (lista el catálogo: id, nombre, nivel, país, bbox, rejilla y nota de la geometría) y `--region <id>`. `resolve_area()` fija la precedencia `--bbox` explícito > `--region` > Ghana. Con `--bbox` explícito no se aplica el polígono ni se anota la región en el manifest. Los ficheros de salida llevan el id de la región (`gh-kumasi_dem_glo30.tif`); para Ghana el nombre no cambia.
- `tests/test_regions.py` (nuevo): 25 tests offline (catálogo, geometría, recorte, manifest, CLI y no-regresión de Ghana).

## Criterios de aceptación

1. **El catálogo de regiones está versionado en el repo y se puede listar y consultar desde la CLI.**
   `uv run python -m pytest tests/test_regions.py -q --no-cov -k "catalogo_esta or pais_y_distrito or bbox_coherente or geometria_de_un_distrito or caja_de_su_geometria or region_inexistente or listar_desde_la_cli"` → `8 passed, 17 deselected`.
   Evidencia de la CLI: `uv run python -m mal_data_climate.data.download --list-regions` →
   ```
   Regiones del catálogo (v1):
     ghana          Ghana                            country   GH  bbox
                    bbox -3.5, 4.5, 1.5, 11.5 (rejilla 0.05°)
     gh-kumasi      Kumasi Metropolitan District     district  GH  polígono
                    bbox -1.78, 6.58, -1.32, 6.88 (rejilla 0.05°)
                    geometría simplificada, no oficial
   ```

2. **Ninguna región está hardcodeada en el código: AOI y Grid se construyen a partir de la entrada del catálogo.**
   `uv run python -m pytest tests/test_regions.py -q --no-cov -k "no_dibuja or vienen_del_catalogo or catalogo_manda"` → `3 passed, 22 deselected`.
   El test `test_el_codigo_no_dibuja_ninguna_region` lee el fuente de `base.py` y falla si aparece `-3.5`, `AOI(` o `Grid(`. `test_el_catalogo_manda_sobre_el_codigo` construye otra región (id `x`, catálogo v7) leyendo un catálogo de prueba: la misma llamada produce otra AOI y otra rejilla.

3. **Una región con geometría poligonal se recorta correctamente y su manifest registra la geometría usada.**
   `uv run python -m pytest tests/test_regions.py -q --no-cov -k "recorta or manifest"` → `5 passed, 20 deselected`.
   `test_una_region_con_poligono_se_recorta_dejando_nodata_fuera`: raster sintético en EPSG:4326 sobre el bbox del distrito → fuera del polígono queda nodata (-32768) y dentro queda dato. `test_el_netcdf_se_recorta_con_la_geometria`: NetCDF (time, lat, lon) → NaN fuera del polígono. `test_el_manifest_registra_la_geometria_de_la_region` y `test_anotar_el_manifest_añade_la_region_a_una_entrada_existente`: la entrada del manifest lleva `region_id`, `catalog_version` y `geometry`. `test_la_cli_recorta_la_region_y_anota_el_manifest`: flujo completo CLI (`--dataset dem --region gh-kumasi`) con `download_dem` simulado → el GeoTIFF sale recortado y el manifest registra la geometría.

4. **Los datos descargados para Ghana siguen siendo los mismos que antes del cambio (sin regresión de cifras).**
   `uv run python -m pytest tests/test_regions.py -q --no-cov -k "ghana or prefijo or coordenadas_de_la_rejilla or sigue_exportando"` → `5 passed, 20 deselected`.
   `AOI_GHANA.bbox == (-3.5, 4.5, 1.5, 11.5)`, `GRID_CHIRPS.resolution == 0.05`, `n_rows == 140`, `n_cols == 100`, `lat[0] == 11.475`, `lat[-1] == 4.525`, `lon[0] == -3.475`, `lon[-1] == 1.475`, y los nombres de fichero siguen siendo `data/raw/chirps/ghana_chirps_monthly_1981_2024.nc` y `data/raw/chirps/ghana_chirps_daily_2023_2024.nc`. La suite existente (`tests/test_download_base.py`, `tests/test_download_chirps.py`, …) sigue en verde sin tocar una línea.

## Evidencia

`uv run python -m pytest tests/ -q`:
```
---------------------------------------------------------------------------
TOTAL                                          1804    319    82%
========== 188 passed, 6 deselected, 13 warnings in 98.24s (0:01:38) ===========
```
(163 tests antes del cambio + 25 nuevos = 188.)

`./init.sh`:
```
[1mProyecto[0m
  [32m✔[0m paquete                mal_data_climate/ presente
  [32m✔[0m pyproject              presente
  [32m✔[0m tests                  17 ficheros de test
  [32m✔[0m rutas absolutas        42 salidas sin rutas absolutas

[1mVerificación[0m
  [32m✔[0m pytest                 188 passed, 6 deselected, 13 warnings in 96.08s (0:01:36)

[1;32m━━ ENTORNO LISTO ━━[0m  1 aviso(s)
```

`uv run ruff check mal_data_climate/ tests/` → `All checks passed!`
`uv run ruff format --check` sobre los ficheros tocados (`regions.py`, `base.py`, `cli.py`, `tests/test_regions.py`) → `4 files already formatted`.

`uv run mypy --strict mal_data_climate/ tests/` → `Found 23 errors in 3 files` — **idéntico a la línea base de HEAD** (verificado con un worktree de HEAD: los mismos 23 errores en `features/build_features.py`, `models/train_model.py` y `visualization/visualize.py`). Los ficheros que toco no tienen ninguno.

`make lint` y `make typecheck` **siguen en rojo, pero no por este cambio**: en HEAD ya fallan (`make lint`: 14 ficheros sin formatear; `make typecheck`: 23 errores). La lista de ficheros es exactamente la misma antes y después. No los he tocado porque están fuera de los ficheros reservados para esta feature (reformatearlos sería un diff ajeno de 14 ficheros).

## Qué falta

- **`jrc_gsw.py` (fuera de alcance)**: `GSW_SLUG = "ghana"` sigue hardcodeado, así que la descarga de GSW para un distrito escribe `ghana_gsw_<producto>.tif`. No afecta a Ghana (sin regresión) pero el nombre no sigue a la región. Requiere tocar `jrc_gsw.py`, que no está en la lista de ficheros reservados.
- **Empaquetado**: `pyproject.toml` declara `packages = ["mal_data_climate"]` sin `package-data`, así que `data/catalog/regions.v1.json` no entraría en el wheel (sí funciona en el repo y con `pip install -e .`). `pyproject.toml` tampoco está en la lista de ficheros reservados: si se quiere el catálogo dentro del paquete, hay que añadir `package-data = {"mal_data_climate" = ["data/catalog/*.json"]}`.
- **README**: la feature es visible para el usuario (bandeja `--region`, `--list-regions`); no lo he tocado porque no está en los ficheros reservados. Lo puede cerrar el líder con `git commit_feature`.
- **Decisiones que conviene registrar al cerrar** (vía `harness finish --decisions`): (a) `regions.py` es la fuente de geometría y `base.py` re-exporta `AOI`/`Grid`/`BBox` para no romper los imports existentes; (b) el catálogo es un JSON versionado dentro del paquete, no código; (c) `--bbox` explícito gana sobre `--region` y desactiva el polígono y la anotación de la región en el manifest; (d) el recorte por polígono usa solo `rasterio` (sin shapely ni pyproj): `rasterize` con dicts GeoJSON, nodata en el raster y NaN en el NetCDF.
