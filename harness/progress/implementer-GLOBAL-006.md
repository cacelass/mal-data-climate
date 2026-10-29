# implementer · GLOBAL-006

- **Fecha:** 2026-10-29
- **Veredicto:** ok

GLOBAL-006 implementado. Deteccion de depresiones a 30m: depression_fill (algoritmo PSA con umbral min_depth), TWI (Topographic Wetness Index), curvatura topografica, detect_depressions (encuentra y caracteriza depresiones), aggregate_depressions_to_grid (agrega atributos, no elevacion media a grid 0.05). create_synth_dem genera DEM con depresiones artificiales controladas. Tests: 13 tests (deteccion, atributos completos, agregacion sin elevacion media, coste por ventana, conteo vs 305 sink, depression_fill, TWI, curvatura, helpers). Pendiente con datos reales: DEM GLO-30 30m para Ghana.
