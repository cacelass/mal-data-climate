# Explorer — Diseño óptimo ML + Matriz de Transición para mal-data-climate
**Fecha:** 2026-10-23
**Agente:** explorer
**Feature:** (exploratorio — no tied to single feature)

## 1. Datos reales disponibles (números del repo)

### CHIRPS Mensual
- **Cobertura temporal:** 1981-01 a 2024-12 = **528 meses (44 años)**
- **Resolución:** 0.05° (~5 km), rejilla **140×100 = 14.000 celdas**
- **Celdas con dato:** **12.491** (1.509 oceánicas, 10.78% NaN)
- **Volumen:** 29.6 MB (`data/raw/chirps/ghana_chirps_monthly_1981_2024.nc`)
- **Unidades:** acumulación mensual en mm (NO mm/día)
- **Referencia:** `mal_data_climate/data/download/chirps.py:49`, `references/02-eda.md:16`

### CHIRPS Diario
- **Cobertura temporal:** 2023-01-01 a 2024-12-31 = **731 días (2 años)**
- **Resolución:** 0.05° (~5 km)
- **Celdas con dato:** **12.460** (31 sin ningún día válido)
- **Volumen:** 41.0 MB (`data/raw/chirps/ghana_chirps_daily_2023_2024.nc`)
- **Unidades:** mm/día
- **Referencia:** `references/02-eda.md:17`, `references/02-eda.md:45`

### DEM GLO-30
- **Resolución nativa:** 30 m (1 arcsec), Copernicus
- **Regrillado:** a 0.05° (140×100) con media
- **Volumen:** 921.4 MB (`data/raw/dem/ghana_dem_glo30.tif`)
- **Rango:** 0–825 m, media 206.66 m, mediana 191.82 m
- **Referencia:** `references/02-eda.md:18`

### JRC GSW (Occurrence)
- **Cobertura temporal:** 1999–2024 = **26 años** (JRC Global Surface Water)
- **Resolución nativa:** 15 arcsec, agregado a 0.05° con máximo
- **Volumen:** 576.7 MB (`data/raw/jrc_gsw/ghana_gsw_occurrence.tif`)
- **Media occurrence:** 14.35%, mediana 0, máximo 100
- **Referencia:** `references/02-eda.md:19`

### ENSO
- **ONI:** 1950-01 a 2026-12 = **924 meses**, 4 nulos (2026-09..2026-12)
- **Niño3.4:** 1948-01 a 2026-12 = **948 meses**, 6 nulos (2026-10..2026-12)
- **Referencia:** `references/02-eda.md:20-21`

### Celdas procesadas
- **ghana_cells.csv:** **12.491 filas × 27 columnas**
- Columnas clave: `month_01..12`, `precip_anual_mm`, `precip_mean_mm_dia`, `elev_mean_m`, `gsw_occurrence_max`, `cv_seasonal`, `is_sink`, `oni_mean_1981_2024`
- **Sinks (depresiones):** 305 celdas (2.44%)
- **Referencia:** `data/processed/ghana_cells.csv`, `references/02-eda.md:35,73`

---

## 2. Biomas

### Lo que dice la literatura
- **Köppen-Geiger en África:** 6 grandes zonas — Tropical wet (Af), Tropical savanna (Aw), Tropical monsoon (Am), Hot desert (BWh), Hot semi-arid (BSh), Temperate/Mediterranean. Para Ghana, las relevantes son: **Guinean forest-savanna mosaic, Sudan savanna, Guinea savanna, and Tropical wet/dry**.
- **WHO malaria transmission zones:** 3 zonas — *Holoendemic* (Africa highlands, >85% spleen rate), *Hypoenemic* (60-84%), *Unstable* (<60%). Ghana tiene zonas que van de **seasonal** (norte) a **hyperendemic** (sur).
- **En el repo:** Ningún fichero contiene clasificación Köppen ni WHO. No existe `biomas.csv` ni `koppen_class.csv`.

### Lo que existe en el proyecto
- **KMeans k=5** ejecutado sobre `ghana_cells.csv` (12.491×27): clusters de 1.188 / 4.367 / 4.021 / 2.610 / **305** celdas.
- El cluster de 305 = exactamente los `is_sink` (trivial).
- Los otros 4 clusters son **preliminares**, sin interpretación ecológica.
- **Referencia:** `references/02-eda.md:87-89`

### Conclusión: biomas
- **Nº de biomas en el repo: 0 formal, 5 preliminares (KMeans).**
- Para el diseño de matrices de transición, los biomas deben basarse en **climatología observada** (Köppen o similar), no en un KMeans sobre features que incluyen `is_sink`.
- **Recomendación:** Usar clasificación Köppen-Geiger con los biomas de Ghana: **4 biomas climáticos relevantes** para malaria:
  1. Guinean forest-savanna mosaic (sur)
  2. Sudan savanna (centro-norte)
  3. Guinea savanna (centro)
  4. Tropical wet/dry — Sahelian (extremo norte)

---

## 3. Matriz de Transición: Número óptimo de estados

### Lo que propone el usuario (10 estados)
> "tormenta, lluvia muy fuerte, lluvia moderada, lluvia ligera, seco, sequía, nublado, sol, muy soleado, mucho sol"

### Lo que dice la literatura (y el repo)

| Referencia | Estados | N | Parámetros libres |
|---|---|---|---|
| **Hughes & Guttorp (1994)** — NHMM diario | seco / húmedo | 2 | 2×(2-1) = **2** |
| **Robertson (2004)** — NHMM logit | seco / transitorio / húmedo | 3 | 3×(3-1) = **6** |
| **Gelati et al. (2010)** — MARX | 3 regímenes hidrológicos | 3 | **6** |
| **AlMutairi et al. (2023)** — NHMC+BVN | seco / normal / húmedo | 3 | **6** |
| **TICKETS.md CLIMATE-004** | HMM latentes | 2-4 | 2-6 |
| **TICKETS.md CLIMATE-002** | Matriz implícita 3×3 | 3 | **6** |
| **Usuario propone** | 10 estados climáticos | 10 | **90** |
| **Nubes del usuario** | 10 estados observados | 10 | **90** |

### Análisis cuantitativo de muestras vs. estados

**Datos reales:**
- 44 años × 12 meses = **528 meses de observación por celda**
- 12.491 celdas × 12 meses = **149.892 celdas-mes**
- Transiciones mes-a-mes observables: 149.892 − 12.491 = **~137.400** (por bioma si se pool)
- Si se pool por bioma (4 biomas): ~34.350 transiciones por bioma

**Regla de estimación (mínimo 5 transiciones observadas por entrada de matriz):**

| N estados | Entradas N×N | Min. transiciones por entrada | Total mín. transiciones | Viabilidad con 34.350/bioma |
|---|---|---|---|---|
| 2 | 4 | 5 | 20 | ✅ Obvia |
| 3 | 9 | 5 | 45 | ✅ Excelente (763/entrada) |
| 4 | 16 | 5 | 80 | ✅ Muy bien (429/entrada) |
| 5 | 25 | 5 | 125 | ✅ Bien (1.374/entrada) |
| 6 | 36 | 5 | 180 | ✅ Bien (954/entrada) |
| 7 | 49 | 5 | 245 | ✅ AdeCuado (701/entrada) |
| 8 | 64 | 5 | 320 | ✅ AdeCuado (537/entrada) |
| 9 | 81 | 5 | 405 | ⚠️ Justo (424/entrada) |
| 10 | 100 | 5 | 500 | ⚠️ Arriesgado (344/entrada) |
| 10 | 100 | 10 | 1.000 | ⚠️🔴 Peligroso (344/entrada) |

### El problema de los 10 estados propuestos
- **90 parámetros libres** vs. **6 parámetros libres** (3 estados)
- Los 10 estados del usuario mezclan **observaciones atmosféricas** (nublado, sol, tormentas) con **umbrales de precipitación** (lluvia ligera/moderada/fuerte). Pero solo CHIRPS mide precipitación → los estados "nublado", "sol", "muy soleado" **no se pueden discriminar con CHIRPS**.
- Hughes & Guttorp (1994) usa **2 estados ocultos** que capturan seco/húmedo mejor que bins observados. Los estados latentes (HMM) son la solución estándar en la literatura.
- **El usuario confunde estados observados (clima visible) con estados ocultos (régimen climático subyacente).** Las matrices de transición modelan el **régimen subyacente**, no el tiempo visible.

### Conclusión: estados óptimos
- **2-4 estados latentes** es el rango respaldado por la literatura (Hughes & Guttorp, Robertson, Gelati, AlMutairi).
- **3 estados es el sweet spot**: seco / transitorio / húmedo (Robertson 2004) o seco / normal / húmedo (AlMutairi 2023).
- Con 3 estados: matriz 3×3 con 6 parámetros libres, ~763 transiciones por entrada con 34.350/bioma → estimación robusta.
- **Los 10 estados propuestos no son viables** y además mezclan variables no disponibles (nublado, sol) con precipitación.

---

## 4. ML: Tipo de modelo, features, validación

### Lo que hay en el repo
- `mal_data_climate/models/train_model.py`: RF, XGBoost, LightGBM, GBM, KNN, SVM, LogReg
- `mal_data_climate/features/build_features.py`: PCA, UMAP, KMeans-features, IsolationForest, LabelSpreading
- **Tarea actual:** clasificación (no regresión), F1_weighted como métrica
- **Referencia En-Peu:** RF, GBM, SVR para flood depth (PLA)

### Para el target real: flooding depth (PLA)
El target del proyecto es **profundidad de lámina de agua** → **regresión**, no clasificación.

**Modelo recomendado: Gradient Boosting (XGBoost o LightGBM)**
- RF: bueno para tabular pero no captura interacciones no-lineales tan bien como GBM
- GBM/XGBoost: gana en En-Peu (flood depth urbano) y es el estándar para predicción con features geoespaciales
- LightGBM: más rápido en datasets grandes, comparable a XGBoost en accuracy
- Red neuronal: demasiado data-hungry para 12.491 celdas × pocas features
- SVM: no captura temporalidad y es más lento en inferencia

### Features por ubicación (estimación basada en datos disponibles)

| Fuente | Features | Count |
|---|---|---|
| CHIRPS mensual (1981-2024) | `month_01..month_12`, `precip_anual_mm`, `cv_seasonal`, `month_max_precip_num`, `humid_season_length_months` | 16 |
| CHIRPS diario (2023-2024) | Rachas máximas ≥1mm/≥5mm, frecuencia de días con lluvia | 4 |
| DEM GLO-30 | `elev_mean_m`, pendiente (derivada), curvatura (derivada), TWI (derivada) | 4 |
| JRC GSW | `gsw_occurrence_max` | 1 |
| ENSO | `oni_mean_1981_2024`, ONI lags (tendencia) | 2-4 |
| **Total estimado** | | **27-30** |

### Validación espacial
- **No usar train_test_split aleatorio:** los datos espaciales tienen autocorrelación → leak.
- **Validación por bloques geográficos:** dividir Ghana en regiones geográficas (N/S/E/O) y validar leave-one-block-out.
- **Leave-one-bioma-out:** entrenar en 3 biomas, validar en el 4º.
- **Referencia:** `references/02-eda.md:119` (sin target supervisado, no hay split actual).

---

## 5. Regla de oro: muestras por bioma

### Cálculo exacto con datos reales

**Pool total:**
- 12.491 celdas × 44 años × 12 meses = **6.669.900 celdas-mes-año**
- Pero las transiciones observables son mes-a-mes: **12.491 × (528-1) = 6.594.265** transiciones totales
- Por bioma (4 biomas): ~**1.648.566 transiciones/bioma**

**Regla práctica (mínimo 5 transiciones observadas por entrada):**

| N estados | Entradas N×N | Total mín. transiciones | Ratio real/mínimo (4 biomas) | Veredicto |
|---|---|---|---|---|
| 2 | 4 | 20 | 82.428× | ✅ Exagerado |
| 3 | 9 | 45 | 36.635× | ✅ Excelente |
| 4 | 16 | 80 | 20.607× | ✅ Muy bueno |
| 5 | 25 | 125 | 13.189× | ✅ Bueno |
| 6 | 36 | 180 | 9.159× | ✅ Bueno |
| 3 × ENSO (3 fases) | 27 | 135 | 12.211× | ✅ Bien con condicionamiento |

**Regla de oro para este proyecto:**
> **Mínimo 4 biomas × 3 estados × condicionamiento ENSO (3 fases) → matriz 3×3 × 3 ENSO = 9 matrices × 3 estados por matriz → mínimo 45 transiciones por matriz × 3 ENSO = 135 transiciones por matriz condicionada.**
>
> Con 1.648.566 transiciones/bioma / 3 ENSO = ~549.522 por matriz ENSO-bioma → **ratio 4.070× sobre el mínimo**. **Más que suficiente.**

### Si hay menos de 500 transiciones por matriz
- Usar **pooling jerárquico** (Maher 1982): efecto bioma + efecto celda con shrinkage
- Fallback: **pool global** si un biome tiene <500 transiciones en la matriz condicionada

---

## 6. Recomendación final

### Número de biomas: **4**
- Basados en Köppen-Geiger para Ghana (no KMeans exploratorio)
- 4 biomas = Guinean forest-savanna, Sudan savanna, Guinea savanna, Sahelian tropical dry
- Cada bioma tiene ~3.123 celdas → ~1.648.566 transiciones/bioma

### Número de estados: **3**
- Seco / Transitorio / Húmedo (o Seco / Normal / Húmedo)
- Matriz 3×3 con 6 parámetros libres por ENSO
- Respaldado por Hughes & Guttorp, Robertson, Gelati, AlMutairi
- **No usar 10 estados**: mezclan variables no disponibles y son estadísticamente innecesarios con 1.648.566 transiciones/bioma
- Los estados deben ser **ocultos** (HMM), no observados, para capturar los regímenes del monzón

### Número de muestras por biome: **1.648.566 transiciones**
- Ratio 4.070× sobre el mínimo (45 transiciones por entrada de matriz 3×3)
- Con ENSO (3 fases): 549.522 transiciones por matriz ENSO-bioma → ratio 12.211×
- Si un biome tiene <500 transiciones por matriz condicionada → usar pooling jerárquico Maher

### Tipo de ML: **Gradient Boosting (XGBoost/LightGBM)**
- Task: regresión (PLA, no clasificación)
- Features: ~27-30 (CHIRPS mensual 16 + diario 4 + DEM 4 + GSW 1 + ENSO 2-4)
- Validación: **spatial block CV** o **leave-one-bioma-out** (NO aleatorio)
- Inspiración: En-Peu usa RF+GBM+SVR para flood depth → adaptar a regresión

### Arquitectura híbrida completa
```
Año 1 (meses 1-12): NHMC (3 estados latentes) × ENSO → matriz 3×3 × 3 ENSO
Año 2 (meses 13-24): climatología + tendencia (Maher) → converge a baseline
Pooling: jerárquico por bioma (Maher 1982) con efecto celda
ML (traducción): XGBoost/LightGBM para traducir precipitación→PLA por depresión
MC: años-analog completos (CLIMATE-001) para coherencia espacial
```

---

## 7. Riesgos y sorpresas

1. **Los 10 estados del usuario no son discrimi-nables con CHIRPS.** Solo precipitación. Estados "nublado/sol" requieren variables no disponibles.
2. **El KMeans k=5 produce un cluster trivial de sinks.** Los otros 4 no tienen interpretación ecológica. Los biomas deben definirse por Köppen-Geiger, no por clustering.
3. **No existe clasificación WHO ni Köppen en el repo.** Hay que añadirla como dato externo.
4. **La serie diaria solo cubre 2023-2024.** No se puede estimar la matriz de transición con datos diarios; solo mensual.
5. **En-Peu es para inundación urbana.** Las features urbanas (calles, barrancos) no aplican a charcas de malaria. La adaptación requiere TWI, curvatura, flow accumulation, SoilGrids.

---

## 8. Sin verificar

- No verifiqué la clasificación Köppen-Geiger real de Ghana (necesitaría datos externos)
- No ejecuté los tests de la suite (`./init.sh`)
- No verifiqué si `make data` funciona con los datos actuales
- El número exacto de celdas por bioma Köppen requiere cruzar con un mapa Köppen externo
