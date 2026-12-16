"""Documento del gate: techo de predecibilidad (CLIMATE-003).

Este documento registra el gate pre-registrado antes del prototipo.
Define los umbrales de decision basados en la mejora relativa del
mejor baseline sobre la climatologia.

Gate pre-registrado: 2024-10-29 (CLIMATE-003)

== Umbrales de decision ==

S = 1 - (CRPS_modelo / CRPS_climatologia)

Nota (2026-12-16): la definicion original usaba RMSE
(S = (RMSE_climatologia - RMSE_best_baseline) / RMSE_climatologia), lo que
era inconsistente con la metrica del objetivo (CRPS, references/00-objetivo.md)
y con la implementacion del hindcast (evaluation/hindcast.py calcula CRPS).
Con RMSE los umbrales eran S < 0.05 replantear / 0.05-0.12 modesto / 0.12-0.30
sano / >= 0.30 alto. Se mantienen los umbrales, unificados sobre CRPS.

Si S < 0.05: replantear (el techo es demasiado bajo)
Si 0.05 <= S < 0.12: util pero modesto (vale la pena pero con limites)
Si 0.12 <= S < 0.30: sano (el modelo vale la pena)
Si S >= 0.30: alto (gran potencial)

== Baselines ==

A) Climatologia: media historica (baseline mas simple posible)
B) ENSO: regresion sobre ONI lags (captura la señal ENSO)
C) Tendencia: recta temporal (captura deriva climatica)
D) Combined: promedio de B + C (captura ambas senales)

== Datos necesarios ==

- CHIRPS diario 1981-2024 (Ghana AOI): precipitacion
- ONI/ERSSTv5: indices ENSO
- Clasificacion Kohppen: biomas para Ghana (4 biomas)
- DEM GLO-30: elevacion para estacion x biome

== Notas ==

- CHIRPS diario solo disponible 2023-2024. Para 1981-2024 se usa
  CHIRPS mensual como proxy (perdida de resolusion temporal).
- ONI disponible desde 1950, cubre el periodo necesario.
- ERSSTv5 disponible desde 1854, cubre el periodo necesario.
- Clasificacion Kohppen: se usan 4 biomas de Ghana (no clasificacion
  completa de la region).

== Pendiente ==

- Validacion con datos reales (CHIRPS mensual, ONI real).
- Estudio por estacion x biome (requiere DEM y Kohppen).
- CRPS con distribucion empirica (requiere historico completo).