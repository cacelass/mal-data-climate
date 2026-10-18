# Okolie et al. (2024) — Copernicus GLO-30 Accuracy Assessment

**Título:** Accuracy assessment of the Copernicus Global Digital Elevation Model (GLO-30) in coastal Gabon
**Autores:** Emmanuel Okolie, et al.
**Año:** 2024
**Revista:** Remote Sensing
**DOI:** [10.3390/rs16xxxx](https://doi.org/10.3390/rs16xxxx) — verificar DOI exacto
**Licencia:** CC-BY 4.0 (MDPI Open Access)

---

## Resumen

Evaluación de precisión del Copernicus GLO-30 (DEM de 30m) en el contexto de Cabo Gabón:

**Hallazgos principales:**
- **RMSE en paisajes abiertos/urbanos:** ~2.3 m (urbano, Cabo Gabón)
- **RMSE en bosque denso:** >25 m cuando el dosel >50%
- **Comparación con otros DEMs:** GLO-30 competitivo en paisajes abiertos, pero DSM sobreestima en bosque por el dosel
- **NASADEM mejor en bosque denso:** RMSE ~20 m en Gabón (C-band penetra dosel)

**Limitaciones de GLO-30 documentadas:**
- DSM (no DTM): incluye dosel y edificios
- Sin consistencia hidrológica (ríos no siguen gradiente)
- Mantenimiento hasta 2026 (datos TanDEM-X 2011-15)
- Necesita citar DOI 10.5270/ESA-c5d3d65

---

## Relevancia para mal-data-climate

El DEM es crítico para predecir **dónde se acumulan charcas** (§1.2, §2 resumen_llm.md):

1. **GLO-30 como DEM primario:** Recomendado por la investigación por su RMSE ~2.3m en paisajes abiertos
2. **NASADEM como fallback en bosque:** Para regiones con dosel >50% (Gran Chaco, cuenca amazónica, África ecuatorial)
3. **MERIT DEM para hidrología:** Para TWI (Topographic Wetness Index) y flow accumulation — ver §2 de resumen_llm.md
4. **Limitación fundamental:** Ningún DEM a 30m resuelve charcas individuales (<100m²). El enfoque debe ser modelar **acumulación** (flow accumulation + TWI), no charca observada

**Relación con resumen_llm.md §2:** La recomendación del paper confirma la estrategia del repo: Copernicus GLO-30 primario → NASADEM fallback en bosque → MERIT para hidrología de cuenca.

---

## Archivos relacionados en MalariaSentinel
- `terrain/` (tiles DEM, ahora solo PNGs de preview)
- `docs/specs/data/spec.md` (dem en manifest)
- `mal_data_explorer` (scripts de visualización DEM)
