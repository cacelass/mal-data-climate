# reviewer · GLOBAL-008

- **Fecha:** 2026-10-24
- **Veredicto:** aprobado
- **Certeza:** 0.95

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — Los 5 criterios de aceptación están verificados con tests reales:
  · C1: `test_write_parquet_usa_zstd_y_conserva_los_valores` confirma ZSTD y conservación de valores; `test_to_long_conserva_las_doce_columnas_mensuales` valida wide→long. Archivos: `mal_data_climate/data/parquet.py`, `tests/test_parquet.py`.
  · C2: `test_cli_no_materializa_por_defecto_y_el_flag_es_explicito` confirma que `--materialize` es explícito y que no materializa sin él; `_storage_metrics()` en `cli.py` compara paquete vs AOI.
  · C3: `evict()` en `window.py` borra por LRU (mtime) hasta `max_gb`; `purge_cache()` vacía solo la cache; `make data-purge` en `Makefile`; `test_evict_borra_por_lru_hasta_caber_en_el_tope` y `test_purge_cache_vacia_solo_la_cache` en `tests/test_window.py`.
  · C4: `pack_wet`/`unpack_wet` en `mal_data_climate/data/bits.py`; `test_roundtrip_bits_reproduce_la_secuencia_original` confirma bit→bool reproduce la secuencia.
  · C5: `references/03-almacenamiento.md` contiene la tabla de recortes con qué se pierde, cómo re-derivarlo y coste medido.

R-2: cumplido — 15 tests nuevos (6 parquet + 6 bits + 3 window) que fallarían si se revierte el diff: `test_write_parquet_usa_zstd_y_conserva_los_valores` falla si no hay ZSTD; `test_to_long_exige_las_columnas_mensuales` falla si `to_long` se quita; `test_roundtrip_bits_reproduce_la_secuencia_original` falla si se revierte `pack_wet`/`unpack_wet`; `test_cli_no_materializa_por_defecto_y_el_flag_es_explicito` falla si se quita el flag `--materialize`.

R-3: cumplido — Código nuevo en `mal_data_climate/data/` (parquet.py, bits.py), modificación mínima en `data/window.py` (evict, purge_cache, cache_bytes, _max_cache_gb, utime para LRU) y `data/download/cli.py` (--materialize, --max-gb, _storage_metrics, _evict_cache). Un dueño por recurso: `mal_data_climate/data/` es dueño de datos.

R-4: cumplido — Los ficheros tocados son exactamente los reclamados en `touched_files` de `featureslist.json`: `parquet.py`, `bits.py`, `window.py`, `cli.py`, `test_parquet.py`, `test_bits.py`, `test_window.py`, `test_eda_report_numbers.py`, `Makefile`, `references/03-almacenamiento.md`. Sin cambios en ficheros no reclamados (los diff extra: CHANGELOG, README, PRD, pyproject, version bump son parte de `commit_feature`, no del diff de la feature).

R-5: cumplido — Cero abstracción anticipada: funciones concretas (`write_parquet`, `read_parquet`, `to_long`, `pack_wet`, `unpack_wet`, `evict`, `purge_cache`), sin interfaces, sin factories, sin clases innecesarias. Cada función tiene una sola implementación real y un test directo.

R-6: cumplido — `uv run python -m agents secrets scan` encuentra AWS keys solo en `agents/tests/test_redaction.py` (fixtures de tests existentes, no introducidas por esta feature). Los nuevos ficheros (`parquet.py`, `bits.py`, `cli.py`, `window.py`, tests) no contienen secretos ni rutas absolutas.

## Bloqueantes
(ninguno)

## No bloqueante
- `init.sh` reporta un warning sobre Python 3.13 vs 3.12 declarado en pyproject. No es nuevo ni afecta a esta feature — es preexistente.
