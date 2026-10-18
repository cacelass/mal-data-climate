# Yamazaki et al. (2017) — MERIT DEM

**Título:** MERIT DEM: A high-resolution global land surface elevation derived from multi-source data sets with state-of-the-art gap filling
**Autores:** Yuji Yamazaki, et al.
**Año:** 2017
**Revista:** Hydrology and Earth System Sciences, 21(4):1769-1786
**DOI:** [10.5194/hess-21-1769-2017](https://doi.org/10.5194/hess-21-1769-2017)
**Licencia:** ODbL (elegida por el proyecto 2026-09-27)

---

## Resumen

MERIT DEM es un DEM global de ~90 m de resolución con las siguientes características:

**Características técnicas:**
- **Resolución:** ~90 m (30 arc-seg)
- **Fuentes combinadas:** SRTM, ASTER GDEM v2, ALOS World 3D
- **Gap filling:** State-of-the-art con corrección sistemática de voids
- **Tipo:** DTM (suelo desnudo) — no incluye dosel/edificios
- **Cobertura:** Global (90°N-90°S, sin gaps polares)

**Ventaja sobre SRTM:**
- Corrección de bias sistemático (MERIT elimina el "hill-shadow" y voids de SRTM)
- Mejor consistencia hidrológica (ríos siguen gradiente real)
- Ideal para TWI (Topographic Wetness Index) y flow accumulation

**Limitaciones:**
- ~90 m es grueso para charcas métricas (ver §2 resumen_llm.md)
- No resuelve charcas individuales (<100m²)
- Mejor para hidrología de cuenca (TWI regional) que para charcas locales

---

## Relevancia para mal-data-climate

MERIT DEM es el DEM **actualmente integrado** en el repo del MalariaSentinel:

1. **Para hidrología de cuenca:** MERIT es el mejor para calcular TWI (Topographic Wetness Index), que es la feature primaria para identificar áreas de acumulación de agua
2. **No para charcas individuales:** 90 m es demasiado grueso. Para charcas, GLO-30 (30 m) es preferido
3. **Decisión de arquitectura:** MERIT para TWI regional → GLO-30 para micro-topografía local
4. **Depresiones del DEM:** El inventario de depresiones (paso 4 de §11.2) se calcula una vez a partir del DEM 30m (GLO-30 o NASADEM)

**Relación con resumen_llm.md §2:** "MERIT DEM (ya en el repo), DTM ~90 m, licencia ODbL elegida 2026-09-27". El repo ya tiene MERIT integrado como DEM base.

---

## Archivos relacionados en MalariaSentinel
- `terrain/` (tiles DEM)
- `data/ghana/manifest.json` (dem entry)
- `mal_commonlib/data/loaders/dem.py` (loader DEM)
