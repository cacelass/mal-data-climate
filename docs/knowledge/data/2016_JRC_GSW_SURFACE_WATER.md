# JRC GSW — Global Surface Water

**Título:** Changes in surface water extent from 1984 to 2017
**Autores:** Pekel, Jean-François, Cottam, Katherine, Wilson, Noel, Anderson, Eric
**Año:** 2016 (Nature, 540:418–422); v1.5 (Yearly/Monthly History)
**Institución:** European Commission, Joint Research Centre (JRC)
**DOI:** [10.1038/nature19101](https://doi.org/10.1038/nature19101)
**Licencia:** CC BY 4.0

---

## Resumen

JRC GSW (Global Surface Water) es un dataset de agua superficial global:

**Características técnicas:**
- **Resolución:** 30 m (Landsat)
- **Cobertura:** Global 1984–presente
- **Tipo:** Clasificación agua/no-agua por píxel
- **Frecuencia:** Mensual, Yearly History, Monthly History

**Versiones:**
- **Occurrence:** Frecuencia de agua (1984-2016) — cuantiles
- **Yearly History:** Presencia/ausencia anual (v1.5: 2022-24)
- **Monthly History:** Presencia/ausencia mensual (v1.5: 2022-24)

**Limitaciones:**
- ~1/3 de los píxeles tiene huecos (nubes, SLC-off Landsat)
- <30 m invisibles (charcas de malaria no detectables)
- Yearly/Monthly History v1.5 solo 2022-24
- Necesita merge con v1.4 para serie completa

**Acceso:**
- Google Earth Engine (única vía actual para Yearly/Monthly History)
- Download directo para Occurrence
- Necesita cuenta GEE + ToS

---

## Transferencia a mal-data-climate

JRC GSW es el **dataset hidrológico más relevante para charcas de malaria**:

1. **Único con señal temporal de agua estacional:**
   - HydroLAKES/HydroRIVERS: estáticos, excluyen charcas (<10 ha)
   - JRC GSW: el único con señal temporal de agua estacional
   - Exactamente la señal de charcas de malaria (§3 resumen_llm.md)

2. **Validación del predictor de charcas (puddle.py):**
   - JRC GSW Monthly History como proxy 30 m para calibrar el modelo
   - Puntos larvarios (ghana_idit, react) para validación externa
   - No como train (1.008 puntos = escasos)
   - Sentinel-1 como validación adicional (radar penetra nubes)

3. **Caracterización de charcas:**
   - Frecuencia de activación (días con agua/30)
   - Persistencia (días consecutivos con agua)
   - Temporada de agua (meses con agua en año)

4. **Exportación desde GEE:**
   - JRC Yearly/Monthly History necesita exportar desde Google Earth Engine
   - Exportar a GeoTIFF por AOI → `jrc_yearly_water` en manifest
   - Acción recomendada en §8.6 paso 3 de resumen_llm.md

---

## Archivos relacionados en MalariaSentinel
- `data/ghana/manifest.json` (jrc_water entry)
- `mal_commonlib/data/loaders/jrc_gsw.py` (loader existente)
- §3 de resumen_llm.md (JRC GSW como dataset hidrológico principal)

---

## Notas de implementación

```python
# pseudo-código de exportación JRC GSW desde GEE
import ee

def export_jrc_gsw(aoi, year, out_path):
    """
    Exportar JRC GSW Monthly History desde Google Earth Engine.
    aoi = GeoJSON AOI
    year = año a exportar
    """
    ee.Initialize()
    
    # Dataset JRC GSW
    dataset = ee.Image('JRC/GSW/YearlyHistory')
    
    # Extraer imagen del año específico
    image = dataset.select('month').slice(year, year+1)
    
    # Clip a AOI
    clipped = image.clip(aoi)
    
    # Exportar
    Export.image.toDrive(
        image=clipped,
        description=f'jrc_gsw_{aoi}_{year}',
        folder='MalariaSentinel',
        region=aoi.bounds().getInfo(),
        scale=30,
        maxPixels=1e13
    )
```

En resumen_llm.md §3: "El más relevante de los tres: el único con señal temporal de agua estacional, exactamente la señal de charcas de malaria"
En §8.6 paso 3: "Exportar JRC Yearly/Monthly History desde GEE a GeoTIFF por AOI → jrc_yearly_water en manifest"
