# explorer · CLIMATE-001

- **Fecha:** 2026-10-23
- **Veredicto:** ok

## Respuesta
Investigación completa del diseño óptimo ML + matrices de transición basada en datos reales del repo.

Hallazgos clave:
1. CHIRPS: 1981-2024 (44 años, 528 meses), 12.491 celdas, 0.05°
2. DEM GLO-30: 30m, 921 MB. GSW: 1999-2024, 577 MB.
3. Biomas: 0 formales en repo. KMeans k=5 da 305 sinks (trivial). Recomendar 4 biomas Köppen.
4. Estados: 3 (seco/transitorio/húmedo) es óptimo, NO 10. Los 10 estados mezclan variables no disponibles (nublado/sol).
5. ML: Gradient Boosting (XGBoost/LightGBM) para regresión PLA. Features: ~27-30. Validación: spatial block CV.
6. Muestras: 1.648.566 transiciones/bioma (ratio 4.070× sobre mínimo). Con ENSO: 549.522 por matriz condicionada.

## Dónde está
- CHIRPS mensual: data/raw/chirps/ghana_chirps_monthly_1981_2024.nc (29.6 MB, 528 meses)
- CHIRPS diario: data/raw/chirps/ghana_chirps_daily_2023_2024.nc (41 MB, 731 días)
- DEM: data/raw/dem/ghana_dem_glo30.tif (921 MB)
- GSW: data/raw/jrc_gsw/ghana_gsw_occurrence.tif (577 MB)
- ghana_cells.csv: 12.491×27, 305 sinks, 4.44% ocupado
- references/02-eda.md: hallazgos EDA completos
- docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md, 2004_ROBERTSON, 2010_GELATI, 2023_ALMUTAIRI
- mal_data_climate/features/build_features.py: pipeline actual (clásificación, no regresión)
- mal_data_climate/models/train_model.py: modelos disponibles (RF, XGB, LGBM, GBM)
- docs/TICKETS.md: CLIMATE-002 menciona matriz 3×3 implícita

## Riesgos y sorpresas
- Los 10 estados propuestos por el usuario no son discrimi-nables con CHIRPS (solo precipitación)
- KMeans k=5 produce cluster trivial de sinks (305). No son biomas reales.
- No existe clasificación Köppen/WHO en el repo. Hay que añadirla.
- La serie diaria solo cubre 2023-2024 (2 años). Matriz de transición requiere datos mensuales.
- En-Peu es urbano. Features urbanas no aplican a charcas de malaria.

## Sin verificar
- Clasificación Köppen-Geiger real de Ghana (requiere datos externos)
- Ejecución de tests ./init.sh
- make data con datos actuales
