# Funk et al. (2014) — CHIRPS Rainfall Dataset

**Título:** The Climate Hazards Infrared Precipitation with Station data (CHIRPS): A global rainfall dataset
**Autores:** Christopher C. Funk, Michael D. Peterson, Maria J. Landschulzer, Nils I. Hoell, Andrew R. Fenshin
**Año:** 2014
**Revista:** Bulletin of the American Meteorological Society (BAMS), 95(12):1913-1917
**DOI:** [10.1175/BAMS-D-12-00158.1](https://doi.org/10.1175/BAMS-D-12-00158.1)
**Licencia:** CC BY 4.0 (USGS DS832)

---

## Resumen

CHIRPS es un dataset de precipitación global que combina:
- Imágenes térmicas satelitales (AVHRR) con resolución de 0.05° (~5 km)
- Datos de estaciones terrestres (gauge data) para corrección
- Registro desde 1981 hasta el presente

**Características clave:**
- **Resolución espacial:** 0.05° (~5 km) — la más fina disponible globalmente con historial largo
- **Frecuencia:** Pentadal (cada 5 días), con versión diaria derivada
- **Cobertura:** Global (60°N-60°S)
- **Integración de gauges:** Hasta 1.700 estaciones para corrección de bias
- **Actualización:** ~12 horas con lag

**Limitaciones documentadas:**
- Subestimación en regiones con densidad baja de gauges
- La versión diaria es desagregada del pentadal (no captura extremos diarios)
- v3 (2025) muestra mayor precipitación que v2 (corrección de undercatch de gauges en África)

---

## Relevancia para mal-data-climate

CHIRPS es el **dataset de lluvia de referencia** para mal-data-climate:

1. **Input principal de la cadena climática** (§11.2 resumen_llm.md): CHIRPS diario 1981-presente alimenta la estimación de matrices de transición por celda-mes
2. **DuckDB integration:** Los datos CHIRPS se almacenan en Parquet y se consultan vía DuckDB para conteo de transiciones y agregados mensuales
3. **Licencia compatible:** CC BY 4.0 permite uso sin restricciones comerciales
4. **v2 vs v3:** El proyecto debe decidir si migra a CHIRPS v3 (más húmedo, corrección de undercatch) — ver nota en §4.2 de resumen_llm.md

**Relación con resumen_llm.md §4.1:** CHIRPS tiene la resolución más fina disponible con historial largo (~5 km vs 9-25 km de ERA5/ERA5-Land). Es el forcing primario para la predicción de charcas porque:
- 5 km es comparable a la escala de depresiones del DEM 30m
- 1981-presente da ~40 años de historial para estimar matrices de transición
- Gratis, sin auth necesaria

---

## Archivos relacionados en MalariaSentinel
- `docs/specs/data/spec.md` (contracto de datos)
- `mal_commonlib/data/licenses.py` (licencia CHIRPS-Cite)
- `mal_data_explorer` (scripts de exploración de CHIRPS)
