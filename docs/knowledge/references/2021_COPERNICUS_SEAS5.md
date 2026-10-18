# Copernicus SEAS5 — Seasonal Forecast System

**Título:** Seasonal forecast system SEAS5 — Documentation and User Guide
**Autores:** ECMWF (European Centre for Medium-Range Weather Forecasts)
**Año:** 2021 (versión actual)
**Institución:** ECMWF / Copernicus Climate Change Service (C3S)
**URL:** [https://cds.climate.copernicus.eu/cdsapp#!/dataset/sseasonal-single-levels-monthly-stats](https://cds.climate.copernicus.eu/cdsapp#!/dataset/sseasonal-single-levels-monthly-stats)
**Licencia:** CC BY 4.0 (Copernicus)

---

## Resumen

SEAS5 es el sistema de predicción estacional del Centro Copernicus de Predicciones Estacionales (C3S), basado en la versión 41r1 del modelo IFS (Integrated Forecast System) de ECMWF:

**Características técnicas:**
- **Resolución:** ~25 km (TCo639, ~0.25°)
- **Lead time:** Hasta ~7 meses (skill significativo hasta ~5-6 meses)
- **Ensemble:** 50 miembros + control
- **Variables:** Precipitación, temperatura, humedad, viento, presión...
- **Frecuencia de inicio:** 3 veces por semana (lunes, miércoles, viernes)

**Skill documentado:**
- Precipitación: skill moderado en regiones tropicales (monzones, Sahel)
- Temperatura: skill alto hasta 6-7 meses
- Skill de precipitación decae rápidamente después de 3-4 meses
- Mejor skill en regiones con fuerte forzamiento ENSO

**Acceso vía CDS:**
- API CDS (misma auth que ERA5)
- Download directo o API Python
- Limitación: ~12k campos/petición

---

## Transferencia a mal-data-climate

SEAS5 es el **tercer miembro del ensemble capa 1** (§10.3 resumen_llm.md):

1. **Híbrido estadístico-dinámico para el año 1:**
   - SEAS5 condiciona los primeros 1-2 ciclos estacionales
   - La cadena Markov×ENSO cubre más allá de 7 meses
   - Sube significativamente el skill del año 1 (donde se mira primero)

2. **Tercer miembro del ensemble (§10.3):**
   - Miembro 1: Markov mes×ENSO + evolutivo
   - Miembro 2: Climatología + tendencia (Maher)
   - Miembro 3: SEAS5 (primer año, estadístico-dinámico)

3. **Limitaciones:**
   - Solo skill hasta ~7 meses (irrelevante a 24 meses más allá)
   - Precipitación tiene skill menor que temperatura
   - En Ghana (África Occidental), el skill ENSO es más débil que en África Oriental

4. **Implementación como tercer miembro:**
   - SEAS5 para los primeros 12 meses
   - Markov×ENSO para meses 13-24
   - Fusión lambda_fusion con pesos OOS por bioma

---

## Archivos relacionados en MalariaSentinel
- `docs/specs/data/spec.md` (ERA5 ya integrado vía CDS)
- `mal_commonlib/data/loaders/era5.py` (loader CDS existente)
- §4.1 de resumen_llm.md (SEAS5 como miembro del ensemble)

---

## Notas de implementación

SEAS5 ya se accede vía la misma auth CDS que ERA5. No necesita nuevo auth:

```python
# pseudo-código de integración SEAS5
def load_seas5(aoi, lead_month, member=None):
    """
    Cargar predicción SEAS5 desde CDS.
    lead_month = 1..7 (skill significativo)
    member = 0..49 (miembro ensemble)
    """
    # Usar misma auth CDS que ERA5
    client = cds.Client()
    dataset = "seasonal-single-levels-monthly-stats"
    
    # Download precipitación y temperatura
    return client.retrieve(dataset, {
        'variable': ['2m_temperature', 'total_precipitation'],
        'year': str(year),
        'month': [str(month)],
        'leadtime': str(lead_month),
        'member': str(member)
    })
```

En resumen_llm.md §12.2 B7: "Híbrido SEAS5 año 1 — Sube bastante el skill del año 1, que es donde se mira primero. Tercer miembro del ensemble."
