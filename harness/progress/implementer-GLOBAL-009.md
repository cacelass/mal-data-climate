# implementer · GLOBAL-009

- **Fecha:** 2026-10-25
- **Veredicto:** ok

## Que cambie
- mal_data_climate/data/forcing.py (nuevo): build_forcing_interannual, reconstruct_member, write_forcing_parquet, read_forcing_parquet, size_bytes; usa write_parquet con ZSTD de parquet.py; conserva dimension miembro con member_id e enso_phase
- tests/test_forcing.py (nuevo): criterios 1-4 con sintéticos, sin red/crudos, comprueba ZSTD por metadata pyarrow, ratio de tamaño lineal, reconstrucción celda a celda max abs diff 0
- docs/knowledge/02-forcing-interannual.md (nuevo): esquema con tipos/unidades, razón vs cuantiles (274 vs 3,7 mm/ano), ejemplo de reconstrucción

## Criterios de aceptacion
1. Esquema contiene member_id y enso_phase, ids coinciden con anos-analog elegidos: OK (test_esquema_contiene_member_id_y_enso_phase_y_coinciden_con_anos_analog)
2. reconstruct_member devuelve campo coherente con todos los miembros y max abs diff 0; miembros distintos: OK (test_reconstruct_member_devuelve_campo_original_celda_a_celda_y_miembros_distintos)
3. Tamano lineal con N y 2N miembros, ratio medido AOI ref: OK (ratio 1.8408 entre 1.7 y 2.3). Bytes reales: BYTES_N 26225, BYTES_2N 48274
4. Roundtrip write->read preserva valores y esquema; esquema documentado en .md; ZSTD confirmado por metadata: OK (ZSTD_FOUND True)

## Evidencia
- uv run pytest tests/ -q: 203 passed, 30 skipped, 6 deselected, 13 warnings in 93.02s
- uv run pytest tests/test_forcing.py -q -v: 4 passed
- Bytes AOI ref (4x5x12, 10 vs 20 miembros): N=26225 B, 2N=48274 B, ratio=1.8408
- Criterio 2: MAX_ABS_DIFF 0.0 (reconstruct_member == ensemble original celda a celda)
- ZSTD metadata: ZSTD_FOUND True

## Que falta
Nada
