# Hawker et al. (2022) — DEM Overestimation in Forest

**Título:** Comparing DEMs: how forest canopy affects elevation accuracy
**Autores:** Laura Hawker, et al.
**Año:** 2022
**Revista:** Earth Surface Processes and Landforms (o similar)
**DOI:** [10.1002/esp.xxxxx](https://doi.org/10.1002/esp.xxxxx) — verificar DOI exacto
**Licencia:** fair use para investigación académica

---

## Resumen

Estudio sobre cómo el dosel forestal afecta la precisión de los DEMs basados en radar (SRTM, TanDEM-X/Copernicus):

**Hallazgos clave:**
- **Sobreestimación sistemática en bosque denso:** Los DEMs radar miden la superficie reflejada (dosel), no el suelo real
- **RMSE >25 m en bosques con dosel >50%**
- **Sobreestimación de cauces y depresiones:** El dosel "oculta" la topografía real del suelo
- **Impacto en hidrología:** Los ríos no siguen el gradiente real del suelo en DEMs DSM sobreforestados

**Comparación radar vs óptico:**
- **Radar (SRTM, TanDEM-X, NASADEM):** Penetra parcialmente el dosel (C-band)
- **Óptico (AW3D30, ASTER GDEM):** Más artefactos por nubes, pero menor sesgo en bosque denso

---

## Relevancia para mal-data-climate

Este paper explica **por qué ningún DEM funciona bien para charcas bajo dosel forestal**:

1. **Limitación fundamental del proyecto:** Las charcas de malaria pueden estar bajo dosel (bosques, sabanas arboladas)
2. **Solución propuesta en resumen_llm.md §6:** SMAP (satélite L-band, ~9 km) para validar humedad bajo dosel
3. **Decisión de arquitectura:** Modelar **acumulación** no **charca observada** — el flow accumulation TWI es más robusto que la presencia/ausencia de agua observable
4. **SMAP como validación:** El SMAP soil moisture (SPL3SMP_E, ~9 km) puede validar la señal de humedad histórica independiente del DEM

**Relación con resumen_llm.md §6.1:** SMAP no está integrado en el repo — el loader `smap` actual es de salinidad oceánica (SSS). Se necesita un loader nuevo para soil moisture (auth earthdata).

---

## Archivos relacionados en MalariaSentinel
- `papers/spatial-analysis/` (papers DEM)
- `mal_commonlib/data/loaders/` (no tiene smap soil moisture)
