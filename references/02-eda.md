# 02 — EDA sobre datos reales (Ghana AOI)

> Fuente: notebooks ejecutados 0-0, 0-1, 0-2 sobre los datos reales descargados. Ningún número es inventado; todo proviene de la ejecución con salidas.  
> Datos: `data/raw/chirps/ghana_chirps_monthly_1981_2024.nc`, `data/raw/chirps/ghana_chirps_daily_2023_2024.nc`, `data/raw/dem/ghana_dem_glo30.tif`, `data/raw/jrc_gsw/ghana_gsw_occurrence.tif`, `data/raw/enso/oni.csv`, `data/raw/enso/nina34.csv`, `data/raw/manifest.json`.  
> **Ronda 2b (corrección de unidades):** CHIRPS v2.0 **mensual** guarda la **acumulación del mes en mm** (no mm/día). La serie **diaria 2023-2024 sí está disponible** (`data/raw/chirps/ghana_chirps_daily_2023_2024.nc`, 41,0 MB, 731 días) y se usa en §2.5.  
> **Ronda 2c:** las cifras de ENSO se **calculan del fichero** en el notebook (no se escriben a mano); la discrepancia entre el producto diario y el mensual de CHIRPS v2.0 se **cuantifica en ambos sentidos** (§1.3); se elimina la columna duplicada `oni_anom`.  
> **Ronda 2d (esta revisión):** **ninguna cifra de este informe está escrita a mano**. `tests/test_eda_report_numbers.py` las **recalcula desde los datos** y falla si dejan de cuadrar con el texto; los 3 notebooks se reejecutaron (la celda 8 del 0-0 ahora imprime el denominador y el porcentaje de celdas-mes) y sus salidas **no contienen rutas absolutas** (lo comprueba `init.sh`).
> **Ronda 3 (atribución estacional corregida):** la viñeta "Efecto regional" de §1.3 tenía la estación **invertida**. Los NetCDF muestran lo contrario: la pérdida es de la **estación seca** (nov–feb, hasta **−29,9 %** en dic-2024) y en la **estación húmeda** (abr–oct) la diferencia es **≤ 0,0004 %** con **0** celdas-mes con diario=0. Además, `tests/test_eda_report_numbers.py` ata al cálculo las **relaciones escritas en prosa** (la equivalencia 1.178,3/365 = 3,23 mm/día y la atribución seco/húmedo): si alguien cambia el signo, la estación o la flecha en el texto, el test falla.

## 1. Qué hay (tamaño, tipos, nulos, cardinalidad, desbalanceo, rarezas)

### 1.1 Datasets crudos

| Dataset | Dimensiones / Filas×Columnas | Tipos | Volumen (disco) | Nulos / NaN | Cardinalidad / notas |
|---|---|---|---|---|---|
| `chirps/ghana_chirps_monthly_1981_2024.nc` (xarray) | `time=528` (1981-01-01..2024-12-01), `lat=140`, `lon=100`; `precip` float32 | `time: datetime64[ns]`, `lat: float64`, `lon: float64`, `precip: float32` (attrs `units=mm`) | **29,6 MB** (29.589.642 B) | **10,78%** NaN globales (océano / fuera de cobertura) | 528 meses × 14.000 celdas. CHIRPS v2.0 mensual = **acumulación del mes en mm** (no media diaria). |
| `chirps/ghana_chirps_daily_2023_2024.nc` (xarray) | `time=731` (2023-01-01..2024-12-31), `lat=140`, `lon=100`; `precip` float32 | ídem (attrs `units=mm/day`) | **41,0 MB** (40.959.017 B) | **11,00%** NaN globales | Serie **diaria** de 2 años: única fuente con resolución día-a-día para rachas. 12.460 de 12.491 celdas con dato (31 sin ningún día válido). |
| `dem/ghana_dem_glo30.tif` (GeoTIFF, Copernicus GLO-30) | Raster nativo ~1 arcsec; regrillado a rejilla CHIRPS (140,100) vía `dem_to_grid(agg='mean')` | int16 nativo → float en grid agregada | **921,4 MB** (921.361.717 B) | **4,21%** NaN en grid CHIRPS (océano/nodata). Nodata nativo -32768 | Elevación media por celda CHIRPS: **min 0,0 m, max 825,42 m, mediana 191,82 m, media 206,66 m**. |
| `jrc_gsw/ghana_gsw_occurrence.tif` (JRC GSW v1.3) | Raster nativo 15 arcsec; agregado a (140,100) con `gsw_to_grid(agg='max')` | uint8 nativo → float | **576,7 MB** (576.734.790 B) | **8,47%** NaN en grid CHIRPS (mar del SE / fuera). Nodata 255 | `occurrence` 0-100 = % tiempo con agua; agregado por **máximo** en celda CHIRPS (conservador para detectar presencia de agua). Media 14,35, mediana 0, máximo 100. |
| `enso/oni.csv` | **924 filas × 3 columnas** (`year,month,oni`) | int64/int, float64 | 11.691 B | **4 nulos (0,144%)**, todos en `oni` (2026-09..2026-12) | 1950-01..2026-12 (924 meses). ONI = anomalía medias móviles 3 meses Nino3.4. Cardinalidad: `year` 77, `month` 12, `oni` 308. |
| `enso/nina34.csv` | **948 filas × 4 columnas** (`year,month,sst_c,sst_anom_c`) | int64/int, float64 | 31.121 B | **6 nulos (0,158%)**: 3 en `sst_c` + 3 en `sst_anom_c` (2026-10..2026-12) | Cobertura **1948-01..2026-12** (empieza 2 años antes que el ONI); anomalía calculada contra climatología 1991-2020. Cardinalidad: `year` 79, `month` 12, `sst_c` 325, `sst_anom_c` 783. |
| `manifest.json` | trazabilidad | JSON | **3,5 KB** (3.534 B) | — | sha256/licencia/atribución por descarga (verificado). 5 entradas: `enso`, `jrc_gsw_occurrence`, `dem`, `chirps`, **`chirps_daily`** (sha256 `f1e187b3…13f827`, 40.959.017 B, CC-BY-4.0, fecha de escritura del fichero). |

> **Nota de trazabilidad (ronda 2b):** el NetCDF mensual se corrigió **en sitio** (solo atributos `units`/`cell_methods`, sin volver a descargar). Su sha256 actual es `0919eb31…94b8c0` (el que registra `data/raw/manifest.json`) y **los valores no cambiaron**: el hash del array de precipitación es `119a404f…919362` (método: `sha256(precip.values.tobytes())`, lo recalcula el test sobre el fichero actual). La entrada `chirps` del manifiesto se regeneró con `write_manifest_entry` conservando el `retrieved_at` original.
>
> **Nota de trazabilidad (ronda 2c):** la entrada `chirps_daily` del manifiesto se generó **desde el fichero ya presente en disco**, sin volver a bajarlo: `uv run python -m mal_data_climate.data.download --dataset chirps_daily` detecta el NetCDF existente y regenera solo su entrada (sha256, bytes, licencia, atribución y fecha de escritura). El CLI queda documentado en el README y su comando está en `--list`.
>
> **Nota de trazabilidad (ronda 2d):** las cifras de este informe están **verificadas mecánicamente**, no escritas a mano. `tests/test_eda_report_numbers.py` las **recalcula desde los datos** (`data/raw/`, `data/interim/`, `data/processed/`) y comprueba que coinciden con lo que dice este texto; si el informe se queda viejo, el test falla diciendo el valor esperado y el que dice el informe. Para regenerarlas: reejecutar los 3 notebooks (`uv run jupyter nbconvert --to notebook --execute --inplace "notebooks/0-0-David Fierrez Mazuera-DescargaDatos.ipynb"`, y análogos para el 0-1 y el 0-2) y volver a lanzar `uv run pytest tests/test_eda_report_numbers.py -v`. Además, `init.sh` falla si las salidas de los notebooks contienen rutas absolutas.

### 1.2 Tablas intermedias/derivadas

| Tabla | Forma | Columnas clave | Notas |
|---|---|---|---|
| `data/interim/ghana_chirps_cell_climatology.csv` | **12.491 filas × 17 columnas** | `lat,lon,month_01..month_12,precip_anual_mm,precip_mean_mm_dia,precip_max_month_mm` | Generada desde `chirps_cell_table` (climatología 1981-2024 por celda×mes). `precip_anual_mm` = suma de los 12 meses; `precip_mean_mm_dia` = `precip_anual_mm / 365`; `precip_max_month_mm` = mes más lluvioso (mm). Solo celdas con dato (12.491 de 14.000; 1.509 oceánicas). 0 nulos, 0 duplicados, cardinalidad de `lat` = 136, de `lon` = 100. |
| `data/processed/ghana_cells.csv` | **12.491 filas × 27 columnas** | Ver §2.1 | Tabla de trabajo por celda con topografía, GSW, estacionalidad, hidrológico-sintético (`sink`). Sin target supervisado (proyecto no supervisado). |
| `data/processed/ghana_regional_monthly.csv` | **528 filas × 4 columnas** | `date,precip_regional_mm_dia,precip_regional_mm_mes,oni` | Serie regional mensual 1981-01..2024-12 (media espacial de celdas con dato): `precip_regional_mm_mes` = acumulación del mes (mm), `precip_regional_mm_dia` = esa cantidad dividida por los días del mes. Media de las **tasas diarias mensuales** (528 meses): **3,217 mm/día**; **total anual medio** (media de la suma de los 12 meses de cada uno de los 44 años): **1.178,3 mm/año**. Los dos números **no** se multiplican entre sí: 1.178,3 mm/año equivalen a **3,23 mm/día** (1.178,3/365) y no a 3,217, porque la media de las tasas mensuales no pondera cada mes por su número de días. **Sin `oni_anom`**: el ONI ya es una anomalía, duplicarlo era redundante (ronda 2c). |

### 1.3 Rarezas a vigilar
- **Unidades críticas (corregido en ronda 2b)**: el mensual de CHIRPS v2.0 es **acumulación mensual en mm**; el diario es **mm/día**. La conversión se hace explícita con el helper `chirps_monthly_mm_per_day(dataset)` (divide por los días de cada mes) y nunca a mano. En toda la documentación y en el README, "mm/día" solo se usa para el diario y para magnitudes derivadas de él.
- **Celdas oceánicas**: ~10,78% NaN en precip mensual, 11,00% en la serie diaria, 4,21% en DEM y 8,47% en GSW. **No se imputan**; se filtran con `notna` al hacer medias/estadísticos regionales. Las 1.509 celdas sin precipitación **no entran** en las tablas (12.491 de 14.000).
- **Agregación DEM/GSW a 0,05°**: `dem_to_grid` promedia elevación en celda CHIRPS; `gsw_to_grid` toma **máximo** de occurrence (sensibilidad a presencia de agua). Esto es deliberado pero implica pérdida de sub-píxel.
- **Sin etiqueta supervisada**: no existe `target_col`. Notebook 0-2 es **exploratorio** (clustering no supervisado), no entrenamiento supervisado.
- **Borde AOI**: cálculo de "sink" (depresión vs 8 vecinos) requiere manejo de bordes/celdas NaN (véase §2.2).
- **Cruce de coordenadas por `float` (bug real encontrado y corregido)**: al leer el CSV y volver a emparejar `lat`/`lon` con la rejilla, el roundtrip de float dejaba **844 de 12.491 celdas sin cruzar** (NaN de elevación/GSW y `is_sink=False` falso). Con cruce redondeado a 6 decimales: **0 celdas sin cruzar**. Esto explica que el conteo de sinks pasara de **284 (falso)** a **305 (real)**. Toda cifra de este informe procede del cruce corregido.
- **Cobertura diaria parcial**: 31 de las 12.491 celdas no tienen **ningún** día válido en la serie 2023-2024 → los análisis de rachas usan 12.460 celdas.
- **Columna `gsw_occurrence_mean` eliminada**: `gsw_to_grid` ya devuelve el **máximo** por celda; mantener una "media" duplicaba el dato con otro nombre y sugería información que no existe. Ahora solo hay `gsw_occurrence_max`.
- **Columna `oni_anom` eliminada** (ronda 2c): `oni_anom` era una copia de `oni`. El ONI de NOAA ya es una anomalía (media móvil de 3 meses del Niño 3.4), así que la tabla regional pasa de 528×5 a **528×4** y no duplica el mismo número con dos nombres.
- **Nulos en las series ENSO (no son ceros)**: `oni.csv` tiene **4 nulos** (2026-09..2026-12) y `nina34.csv` **6 nulos** (2026-10..2026-12): son los meses más recientes aún no publicados por NOAA. Los nulos **no se rellenan con 0** (0 significaría "El Niño neutro"); se detectan con `isna()` y se excluyen de medias y correlaciones. La cobertura del Niño 3.4 empieza en **1948-01**, dos años antes que el ONI (1950-01).
- **El diario y el mensual de CHIRPS v2.0 NO son el mismo producto** (ronda 2c, cuantificado en ambos sentidos sobre las **12.460 celdas con ≥1 día válido**, 24 meses ⇒ **299.040 celdas-mes**):
  - **Sentido 1 (diario=0, mensual>0): 34.255 celdas-mes (11,45%)**. Ocurre **solo** en meses de precipitación baja: el valor mensual de esas celdas está siempre **por debajo de 5 mm** (máx. 5,00 mm) y **no hay ni un solo día sin dato** en ellas (28–31 días válidos).
  - **Sentido 2 (diario>0, mensual=0): 0 celdas-mes**. El diario **nunca** supera al mensual: `max(suma_diaria − mensual) = 0,000214 mm` (redondeo de floats).
  - **No es un hueco de cobertura**: la serie diaria cubre 731 días consecutivos (2023-01-01..2024-12-31, sin saltos) y los valores discrepantes son `0.0`, no `NaN`.
  - **Efecto regional**: la pérdida es de la **estación seca** (nov–feb): el diario regional queda por debajo del mensual hasta **−29,9 %** (dic-2024), **−16,9 %** (dic-2023) y **−11,8 %** (ene-2024) — celda 8 del notebook 0-0, columna `dif_regional_pct`. En la **estación húmeda** (abr–oct) la diferencia regional es **≤ 0,0004 %** y no hay **ninguna** celda-mes con diario=0; marzo es transicional (2024: **−0,017 %**, 36 celdas-mes).
  - **Lectura (mecanismo probable, no verificado en el código de CHC)**: el diario de CHIRPS v2.0 es una *disaggregation* del producto mensual/pentadal a 0,05° redistribuida con campos CFS; al desagregar, la precipitación muy pequeña puede quedar repartida en ceros y el total se pierde, mientras el mensual conserva la acumulación. Por eso el desacuerdo es **unidireccional** y solo aparece donde el total mensual es pequeño.
  - **Consecuencia práctica**: el diario **no puede** usarse para reconstruir el mensual ni al revés; y los ~11,5% de celdas-mes donde el diario vale 0 **no** son "días secos" garantizados, sino celdas donde el producto no ha repartido la precipitación. Los ceros se concentran en la **estación seca** (viñeta anterior), pero un 0 del diario no significa que ese día concreto no lloviera. Las rachas de §2.5 heredan esta caution (un 0 del diario puede ser un artefacto de desagregación, no lluvia ausente).

## 2. Hallazgos del EDA

### 2.1 Climatología y gradiente espacial
- **Rejilla**: 140×100 = 14.000 celdas, resolución 0,05° (~5 km). AOI Ghana (-3,5,4,5,1,5,11,5).
- **Precipitación**: fuertemente estacional. Climatología mensual por celda muestra un **gradiente norte-sur** claro (sur más húmedo, norte más seco), coherente con régimen monzónico de África Occidental. Mes máximo en junio-septiembre para el norte del país (ver `month_max_precip`).
- **Valores por celda** (12.491 celdas con dato): precipitación anual media **1.178,3 mm/año** (mediana 1.134,5; mín 681,4; máx 2.249,8; std 211,8) ⇒ media diaria **3,23 mm/día** (mín 1,87; máx 6,16). Mes más lluvioso: media **225,6 mm/mes** (mín 143,2; máx 547,3).
- **Climatología regional mensual** (media espacial, mm/día): Ene 0,24 · Feb 0,73 · Mar 2,12 · Abr 3,35 · May 4,42 · **Jun 5,66** · Jul 5,07 · Ago 5,02 · **Sep 6,16** · Oct 4,21 · Nov 1,19 · Dic 0,43. Anual regional: **1.178,3 mm/año** (rango 853,2 – 1.385,4 entre años).
- **Valores mensuales (mm)**: 149.892 valores válidos; rango 1,15e-07 – 547,30; media 98,19; mediana 100,88; **skew 0,38**, **kurtosis -0,63** (cola izquierda, propia de la estacionalidad: muchos meses secos en el mismo mes, no errores).
- **Agua superficial (JRC GSW occurrence)**: concentración en zonas bajas/humedas (suroeste/costas y áreas de inundación estacional). Agregado como máximo por celda CHIRPS: media 14,35, mediana 0, máximo 100.

### 2.2 Topografía, depresiones (sinks) y relación con precipitación/agua
- **Elevación**: media/mín/máx por celda CHIRPS calculadas desde `dem_to_grid`. Rango 0–825,42 m; media 206,66 m, mediana 191,82 m; Ghana mayoritariamente llano/ondulado con elevaciones modestas.
- **Indicador de depresión ("sink")**: se define como **celda cuya elevación es menor que la de sus 8 vecinos** (8-connectividad). Implementado con cuidado en:
  - **bordes** del AOI (se ignoran vecinos fuera de malla o se tratan según disponibilidad),
  - **celdas con DEM nodata/NaN** (se excluyen del conteo de sinks válidos),
  - **océano** (NaN) no se considera depresión terrestre.
- **Resultado (ejecución con salidas, notebook 0-1)**: **305 celdas sink** en la rejilla de 14.000, es decir **305 de 12.491 celdas con dato (2,44%)**. Con la exigencia estricta de 8 vecinos válidos serían 281. Distribución espacial en `reports/figures/eda_sinks_map.png`. **0 celdas de la tabla quedan sin cruzar con la rejilla y 0 tienen DEM nodata.**
- **Relación con precipitación/agua**: las zonas con mayor precipitación estacional se solapan parcialmente con áreas de menor elevación y de mayor `gsw_occurrence` (agregado a 0,05°, lo que limita la resolución sub-píxel).
- **Coeficiente de variación estacional, mes/longitud de temporada húmeda, precip máx mensual** calculados por celda: `cv_seasonal` media 0,795 (0,51–1,24); `month_max_precip_num` media 7,97 (5–10); `humid_season_length_months` media 6,08 (3–8).

### 2.3 Variabilidad interanual y efecto ENSO
- **Serie regional**: `chirps_regional_series` sobre celdas con dato genera serie mensual regional (528 meses). Se integra con ONI (`read_oni`).
- **Climatología mensual regional**: perfil anual claro con máximo estacional (§2.1).
- **Variabilidad interanual**: hay variabilidad considerable año-a-año (rango anual 853,2 – 1.385,4 mm/año).
- **Relación ENSO**: correlación entre precipitación regional y ONI con **shift temporal** (lags) y comparación **El Niño vs La Niña**:
  - corr(precip_reg, ONI) lag 0/1/2/3 = **-0,027 / -0,028 / -0,032 / -0,035** (señal **débil y negativa**);
  - media por fase: El Niño **2,87 mm/día** (n=141 meses), La Niña **2,78 mm/día** (n=137), neutral **3,65 mm/día** (n=250).
  - Coherente con la literatura (§1 de `references/01-estado-del-arte.md`): en África Occidental la señal ENSO sobre la precipitación es **estacional-dependiente y moderada**, no lineal.

### 2.4 Clustering no supervisado (exploratorio)
- Notebook 0-2 carga `ghana_cells.csv` (12.491 × 27), estandariza las features seleccionadas (incluye `precip_anual_mm` en mm/año, `precip_mean_mm_dia` en mm/día y `precip_max_month_mm` en mm/mes), intenta el pipeline real del proyecto `train_models` con `strategy='kmeans_features'` y cae en **KMeans propio (k=5, n_init=20, seed 42)** porque el pipeline exige `y` con ≥2 clases (documentado en la salida: *«ERROR usando train_models: This solver needs samples of at least 2 classes…»*).
- **Silhouette 0,304**; tamaños: 1.188 / 4.367 / 4.021 / 2.610 / **305** celdas. Mapa espacial en `reports/figures/eda_clusters_espaciales.png` (**12.491 de 14.000** celdas con cluster asignado).
- **Caveat**: el cluster de 305 celdas es exactamente el conjunto de `is_sink` (media 1,0 en ese cluster), porque `is_sink` entra como feature: el clustering separa los sinks trivialmente, no por señal ambiental. Interpretación como **biomas preliminares** (alimentará `CLIMATE-002`), **exploratorio, sin modelo de producción**.

### 2.5 Rachas de lluvia 2023-2024 (proxy del criterio 7–14 días)
Con la serie **diaria** (731 días, mm/día) se mide, por celda y año, la racha de días consecutivos con lluvia por encima de un umbral. La racha máxima se calcula vectorizada y **se verifica contra una cuenta lenta** en 20 celdas aleatorias (notebook 0-1, salida *«Verificación de la racha máxima (20 celdas aleatorias, 2023): OK»*).

| Umbral | Año | Celdas con dato | Nº rachas | Racha mediana | Racha p95 | Racha máx | % celdas con racha ≥7 | % celdas con racha ≥14 | Racha máx mediana (celda) |
|---|---|---|---|---|---|---|---|---|---|
| ≥1 mm/día | 2023 | 12.460 | 747.075 | 1 día | 5 días | **22 días** | **48,33%** | **1,77%** | 6 días |
| ≥1 mm/día | 2024 | 12.460 | 638.244 | 1 día | 6 días | **19 días** | **74,33%** | **1,69%** | 8 días |
| ≥5 mm/día | 2023 | 12.460 | 643.487 | 1 día | 4 días | 17 días | 22,96% | 0,10% (13 celdas) | 5 días |
| ≥5 mm/día | 2024 | 12.460 | 568.078 | 1 día | 4 días | 18 días | 34,33% | 0,17% (21 celdas) | 6 días |

**Relación con topografía y agua (umbral ≥1 mm/día, 2023-2024):**
- sinks: n=305, **77,4%** con racha ≥7 días y **3,9%** con racha ≥14 días; no-sink: n=12.155, **78,6%** ≥7 y **3,3%** ≥14. Racha máxima media 8,8 días en ambos grupos.
- Spearman(racha máxima, elevación) = **-0,082**; Spearman(racha máxima, GSW occurrence) = **-0,069**. Con umbral ≥5 mm/día: -0,116 y -0,091.
- **Conclusión**: las rachas de días de lluvia **no discriminan** los sinks. La lluvia diaria es un **proxy pobre** del criterio "agua encharcada ≥7–14 días": un día de lluvia no implica agua superficial, y el balance real depende de ETo, infiltración y humedad de suelo. Figura: `reports/figures/eda_rachas_lluvia_7_14_dias.png`.
- **Cautión adicional (ronda 2c)**: los ceros del producto diario no son siempre "día sin lluvia" (§1.3): en 11,45% de las celdas-mes el diario vale 0 mientras el mensual del mismo mes es >0, y esos casos se concentran en la **estación seca** (§1.3, viñeta "Efecto regional"). Las rachas medidas aquí heredan ese sesgo **a la baja** (una racha puede cortarse porque el diario no repartió la precipitación), así que las cifras de rachas son cota inferior, no estimación exacta.
- **Cobertura**: la serie diaria cubre **2023-2024 (731 días)**, no 1981-2024 ni el horizonte de proyección de 24 meses.

## 3. La pregunta de SCOPE-001, respondida por escrito

**Pregunta:** *"¿Qué probabilidad de activación (agua ≥ 7–14 días) tiene cada depresión del DEM, mes a mes, en cada trayectoria Monte Carlo de 24 meses?"*

### ¿Qué SÍ permiten estos datos?
- **Inventario estático de depresiones** conceptualmente viable con DEM GLO-30 (30 m) + GSW para calibración; a escala 0,05° agregada tenemos elevación y detección de "sinks" relativa (**305 celdas, 2,44%** de las 12.491 con dato).
- **Forzamiento climático histórico**: CHIRPS mensual 1981-2024 (528 meses) + ONI/Niño3.4 cubren variabilidad interanual y permiten construir climatología, matrices por fase ENSO y años-analog.
- **Contexto topográfico/hidrológico**: elevación, pendiente relativa, GSW occurrence dan features para traducir clima a activación.
- **Base para enfoque estadístico**: Markov×ENSO + Monte Carlo años-analog es coherente con literatura (Hughes&Guttorp, Robertson, AlMutairi) y con los datos disponibles.
- **Secuenciación día-a-día (parcial)**: la serie diaria 2023-2024 **sí permite** medir rachas de lluvia y sus diferencias entre celdas (§2.5).

### ¿Qué NO permiten directamente con lo que hay ahora?
- **El mensual NO puede sostener el criterio 7-14 días.** Aunque el mensual es la acumulación del mes en mm, **agregar a mes pierde la duración de las rachas, los lapsos secos y la secuenciación** imprescindibles para "agua ≥ 7–14 días". (Corrección de la ronda 2b: el problema **no son las unidades**, es la resolución temporal.)
- **La serie diaria 2023-2024 existe y se ha analizado (§2.5), pero NO valida el criterio**: las rachas de lluvia no separan sinks de no-sinks (77,4% vs 78,6% con racha ≥7 días; Spearman con elevación -0,082) y además no cubre 1981-2024 ni el horizonte de 24 meses. Sirve como **proxy exploratorio**, no como criterio de activación.
- **Balance hídrico completo**: falta **ETo/evaporación** (FAO-56 con ERA5-Land) para pérdidas, **humedad/suelo** (SoilGrids 250 m, SMAP) para infiltración/capacidad, crucial para persistencia. Sin ellos solo se puede hacer aproximaciones topográficas+precipitación.
- **Observación/calibración directa de charcas**: GSW occurrence es proxy estacional (30 m) con limitaciones (nubosidad, sombra, detección bajo dosel). **No hay inventario validado de charcas con duración ≥7-14 días** como ground truth.
- **Horizonte 24 meses con skill garantizado**: literatura muestra decaimiento (año 1 jugoso, año 2 tiende a climatología); el **gate pre-registrado S = 1-CRPS_modelo/CRPS_climatología** (CLIMATE-003) **aún no se ha calculado** — es necesario antes de construir el pipeline completo (umbral < 0.05 → replantear).

### ¿Qué falta concretamente?
| Falta | Impacto | Acción sugerida |
|---|---|---|
| **CHIRPS diario largo (1981-2024)** | **Alto**: la serie actual cubre 2 años y no el horizonte de proyección | Descargar/obtener la serie diaria completa; si no, el histórico de rachas queda como evidencia de 2 años. |
| **ETo/evaporación** (ERA5-Land, FAO-56: tmean, hr, viento, radiación) | **Bloqueante para el criterio**: sin pérdidas evaporativas no hay balance hídrico | Integrar vía API/CDS con credenciales; ya referenciado en objetivos. |
| **SoilGrids 250 m** (textura, capacidad de campo, porosidad) | Alto (infiltración) | Pendiente loader; crítico para balance hídrico por depresión. |
| **SMAP soil moisture** | Medio-Alto (validación bajo dosel) | Pendiente; útil para chequeo independiente. |
| **DEM hidrológicamente consistente** (MERIT para flow accumulation/TWI) además de GLO-30 | Alto (flujo hacia depresiones) | Combinar GLO-30 (inventario depresiones) + MERIT (hidrología) según estrategia del proyecto. |
| **Validación de activación** (observaciones de charcas persistentes) | Alto (calibración/validación) | Buscar fuentes o usar JRC GSW estacional como proxy con cautela. |
| **Gate S (CLIMATE-003)** | Crítico (go/no-go) | Calcular 1-CRPS/CRPS sobre años-analog antes de comprometer el pipeline. |

**Respuesta en dos frases (para el resumen):**  
Con la precipitación **mensual** (que es acumulación en mm) no se puede demostrar la persistencia ≥7–14 días porque la agregación mensual pierde la secuenciación; la serie **diaria 2023-2024 sí existe** y permite medir rachas (48,3% de celdas con racha ≥7 días en 2023 y 74,3% en 2024, máximo 22 días), pero **esas rachas de lluvia no discriminan los sinks** (77,4% vs 78,6%; Spearman con elevación -0,082), de modo que el criterio de activación queda **pendiente de un balance hídrico con ETo/ERA5, SoilGrids y SMAP**, no de más precipitación. Aun así, CHIRPS mensual 1981-2024 + ONI + DEM GLO-30 + JRC GSW **sí permiten** construir el inventario de depresiones (305 sinks), climatología/ENSO y el esqueleto estadístico (años-analog Markov×ENSO), pero faltan ETo/ERA5, SoilGrids, SMAP, la serie diaria larga y el estudio de techo **CLIMATE-003 (gate S)** antes de comprometer el pipeline completo a 24 meses.

## 4. Qué se descarta y qué se conserva de esta exploración

### Se conserva (pasa a pipeline)
- **CHIRPS mensual 1981-2024** (mm de acumulación mensual) como base histórica para climatología, variabilidad interanual y condicionamiento ENSO.
- **CHIRPS diario 2023-2024** (mm/día) como fuente de rachas: métricas de persistencia de lluvia, contraste sink/no-sink y detección de celdas sin cobertura diaria.
- **ONI/Niño3.4** para estratificación por fase ENSO y matrices de transición condicionadas.
- **DEM GLO-30 + agregación a rejilla CHIRPS** para elevación y cálculo de **sinks** (depresiones relativas) con reglas explícitas de bordes/nodata.
- **JRC GSW occurrence** (máximo por celda) como proxy de presencia de agua superficial para calibración/validación.
- **Enfoque años-analog completos + Markov×ENSO + Monte Carlo** (coherente con literatura y datos).
- **Tablas reproducibles**: `ghana_chirps_cell_climatology.csv` (12.491 × 17), `ghana_cells.csv` (12.491 × 27), `ghana_regional_monthly.csv` (528 × 4).
- **Clustering exploratorio** como insumo para `CLIMATE-002` (biomas preliminares).
- **Figuras derivadas**: `eda_chirps_climatologia_mensual.png`, `eda_chirps_anual_regional.png`, `eda_sinks_map.png`, `eda_relaciones_topo_precip_gsw.png`, `eda_rachas_lluvia_7_14_dias.png`, `eda_clusters_espaciales.png`.

### Se descarta / pospone (no ahora)
- **Entrenamiento supervisado "listo para producción"**: no hay target; todo es exploratorio/no supervisado.
- **Inferir persistencia ≥7-14 días desde el mensual**: metodológicamente incorrecto — requiere datos diarios.
- **Usar rachas de días de lluvia como criterio de activación**: son un proxy que **no discrimina los sinks** (§2.5); el criterio exige balance hídrico (ETo + infiltración + humedad de suelo).
- **Imputación masiva de celdas oceánicas/nodata**: se filtran, no se inventan valores.
- **Forzar `preprocess_data` del proyecto a un dominio sin target supervisado**: en notebook 0-1 se documenta el uso/intento y se justifica el enfoque equivalente cuando no encaja (ver notebook con salidas).
- **Columnas duplicadas o engañosas** (`gsw_occurrence_mean`): eliminadas; `gsw_occurrence_max` es la única versión.
- **Optimizar/embellecer figuras adyacentes**: solo figuras necesarias para responder a los hallazgos.
- **Asumir estacionariedad sin corrección evolutiva**: literatura recomienda corrección de tendencia + gate pre-registrado (pendiente CLIMATE-003).
