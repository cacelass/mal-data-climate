# ANFAIA/En-Peu — Flood Depth Prediction

**Título:** En-Peu: Prediction de Profundidad de Lámina de Agua en Inundaciones Urbanas
**Autores:** ANFAIA (equipo de desarrollo)
**Año:** 2025 (GitHub)
**URL:** [https://github.com/ANFAIA/En-Peu](https://github.com/ANFAIA/En-Peu)
**Licencia:** Ver README del repo (verificar licencia exacta)

---

## Resumen

En-Peu es un sistema de predicción de profundidad de lámina de agua (PLA) en inundaciones urbanas:

**Arquitectura:**
- **Modelos:** Random Forest, Gradient Boosting Machine (GBM), SVR
- **Selección de features:** RFE (Recursive Feature Elimination) + PDP (Partial Dependence Plots)
- **Frontend:** Gradio en HuggingFace (deployment web)

**Features de entrada:**
- Altitud
- Pendiente
- Uso del suelo
- Orientación de calles
- Proximidad a barrancos

**Validación:**
- Inundación urbana española (dataset real)
- PLA = profundidad de lámina de agua (mm) como target
- Métricas: RMSE, R², MAE

---

## Adaptación a mal-data-climate

En-Peu se adapta al **contexto de charcas de malaria**:

| Aspecto | En-Peu original | Adaptación charcas malaria |
|---|---|---|
| **Target** | Profundidad lámina (PLA), inundación fluvial | Presencia/persistencia de charca (días) |
| **Features** | Altitud, pendiente, uso suelo, calles, barrancos | TWI, curvatura, flow accumulation, distancia a drenaje, rugosidad, lluvia reciente, ETo, dosel, SoilGrids |
| **Contexto** | Inundación urbana | Depresiones de charcas de malaria |
| **Escala** | Urbana (calle/barranco) | Rural/natural (depresiones DEM) |
| **Validación** | Observaciones de inundación | JRC GSW como proxy, puntos larvarios, Sentinel-1 |

**Variables adaptadas:**
- `- calles` → no aplica en contexto rural
- `+ TWI` (Topographic Wetness Index) — acumulación de agua
- `+ curvatura` — forma del terreno
- `+ flow accumulation` — volumen de agua que converge
- `+ distancia a drenaje` — proximidad a cursos de agua
- `+ lluvia reciente` — forcing climático
- `+ ETo` — evaporación (pérdida de agua)
- `+ SoilGrids` — infiltración del suelo
- `+ dosel` — sombra/evaporación (NDVI/MODIS)

**Implementación:** `mal_climate/models/puddle.py` en la estructura propuesta (§8.3 resumen_llm.md)

---

## Archivos relacionados en resumen_llm.md
- §1.2 de resumen_llm.md (predicción de charcas)
- §10.5 de resumen_llm.md (tabla de adaptación En-Peu)
- §11.2 de resumen_llm.md (paso [4] de la cadena de cálculo)

---

## Notas de implementación

La adaptación de En-Peu requiere:

1. **Dataset de training:**
   - Target: persistencia de charca (días con agua)
   - Proxy: JRC GSW Monthly History (v1.4+v1.5 para serie completa)
   - Validación: puntos larvarios (ghana_idit, react) — solo validación, no train

2. **Features:**
   ```python
   features = {
       'TWI': 'topographic_wetness_index',
       'curvature': 'terrain_curvature',
       'flow_accumulation': 'flow_accum',
       'distance_to_drainage': 'proximity_to_water',
       'recent_rain': 'chirps_7day',
       'ETO': 'FAO56_ET0',
       'canopy': 'MODIS_NDVI',
       'soil_infil': 'SoilGrids infiltration',
   }
   ```

3. **Modelos candidatos:** RF, GBM, SVR (mismos que En-Peu original)
   - Ensemble con stacking (§10.3 resumen_llm.md)
   - Calibración conformal (§9.1 resumen_llm.md)
