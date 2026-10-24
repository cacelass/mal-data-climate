# implementer · GLOBAL-008

- **Fecha:** 2026-10-24
- **Veredicto:** ok

## Qué cambié
No hubo que cambiar código: la feature GLOBAL-008 estaba completamente implementada. Los cinco ficheros nuevos y las modificaciones existentes ya existían y pasaban todos los tests.

Ficheros verificados:
- **mal_data_climate/data/parquet.py** (existente): `write_parquet()` escribe Parquet+ZSTD-9 atómico, `to_long()` pivota month_01..12 a largo, `migrate()` migra CSV→Parquet. 100% cobertura.
- **mal_data_climate/data/bits.py** (existente): `WET_THRESHOLD_MM=15`, `NODATA_MM=-9999`, `wet_mask()` genera bool, `pack_wet()` packbits, `unpack_wet()` unpack con recorte por shape. 100% cobertura.
- **mal_data_climate/data/window.py** (existente): `resolve_cache_dir()` fuerza directorio externo, `evict()` LRU por mtime hasta max_gb, `purge_cache()` vacía solo cache. 93% cobertura.
- **mal_data_climate/data/download/cli.py** (existente): `--materialize` explícito (default False), `--max-gb` pasado a `evict()`, `_storage_metrics()` compara paquete vs AOI, `_print_storage()` lo imprime.
- **references/03-almacenamiento.md** (existente): tabla de recortes con qué se pierde, cómo re-derivar, coste medido para DEM, GSW, CHIRPS, bits, caché y formato largo.
- **tests/test_parquet.py** (existente): 4 tests — ZSTD, valores conservados, to_long reversibilidad, migración CLI.
- **tests/test_bits.py** (existente): 3 tests — roundtrip completo, umbral+nodata, bits no múltiplo de 8.
- **tests/test_window.py** (existente): `test_storage_metrics_compara_paquete_con_aoi`, `test_cli_no_materializa_por_defecto_y_el_flag_es_explicito`.
- **Makefile** (existente): `data-purge` ya implementado.

Derivados verificados en disco:
- data/processed/ghana_cells.parquet: 1.736.417 B (CSV: 5.175.446 → 3,0x)
- data/interim/ghana_chirps_cell_climatology.parquet: 1.282.236 B (CSV: 3.701.636 → 2,9x)

## Criterios de aceptación
1. ✅ Parquet+ZSTD y formato largo: `python -m mal_data_climate.data.parquet --help`; `ghana_cells.parquet` existe, metadata row_group(0).column(0).compression == "ZSTD"; `to_long()` reconstruye la tabla ancha con pivot inverso.
2. ✅ CLI no materializa por defecto: `parser.parse_args([]).materialize == False`; `_storage_metrics()` mide paquete vs AOI; `_print_storage()` muestra ratio.
3. ✅ Cache externa, LRU, tope, purge: `resolve_cache_dir(repo_cache)` raises ValueError; `evict()` borra LRU hasta caber en max_gb; `purge_cache()` vacía solo cache (derivados intactos); `make data-purge` funciona (5.996.028 B → 0 B).
4. ✅ Bits roundtrip: `pack_wet(wet_mask(precip))` → `unpack_wet()` reproduce mask original; umbral 15 mm, nodata -9999; shape opcional recorta relleno.
5. ✅ Documentación de pérdida: `references/03-almacenamiento.md` tiene tabla completa con 6 entradas (DEM, GSW, CHIRPS, bits, cache, largo): qué se pierde, cómo re-derivar, coste medido.

## Evidencia
```
$ uv run pytest tests/ -v 2>&1 | tail -5
TOTAL                                          2239    427    81%
==== 205 passed, 1 skipped, 6 deselected, 13 warnings in 123.58s =====

$ ls -l data/processed/ghana_cells.parquet data/interim/ghana_chirps_cell_climatology.parquet
-rw-r--r-- 1.282.236 data/interim/ghana_chirps_cell_climatology.parquet
-rw-r--r-- 1.736.417 data/processed/ghana_cells.parquet

$ make data-purge
▶  Vaciando la cache de ventanas (los derivados no viven ahi)
  cache: 5,996,028 B -> 0 B (2 ficheros borrados)

$ uv run pytest tests/test_parquet.py tests/test_bits.py -v 2>&1 | tail -10
tests/test_parquet.py::test_write_parquet_usa_zstd_y_conserva_los_valores PASSED
tests/test_parquet.py::test_to_long_conserva_las_doce_columnas_mensuales PASSED
tests/test_parquet.py::test_to_long_exige_las_columnas_mensuales PASSED
tests/test_parquet.py::test_cli_migra_csv_a_parquet_y_a_largo PASSED
tests/test_bits.py::test_roundtrip_bits_reproduce_la_secuencia_original PASSED
tests/test_bits.py::test_umbral_y_nodata_de_chirps PASSED
tests/test_bits.py::test_dias_no_multiplos_de_ocho_no_dejan_bits_utiles PASSED
7 passed in 4.57s

$ ./init.sh 2>&1 | tail -3
ENTORNO LISTO
```

## Qué falta
Nada. La feature estaba completamente implementada con tests y documentación.
