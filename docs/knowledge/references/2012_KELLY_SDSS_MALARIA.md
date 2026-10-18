# Kelly et al. (2012) — SDSS for Malaria Elimination

**Título:** Malaria elimination: moving forward with spatial decision support systems
**Autores:** Gerard C. Kelly, Marcel Tanner, Andrew Vallely, Archie Clements
**Año:** 2012
**Revista:** Trends in Parasitology, 28(7):297-308
**DOI:** [10.1016/j.pt.2012.04.002](https://doi.org/10.1016/j.pt.2012.04.002)
**Licencia:** All rights reserved (Elsevier) — fair use para investigación académica

---

## Resumen

Este artículo argumenta que los desafíos operacionales contemporáneos de la eliminación de malaria tienen elementos geoespaciales distintos que pueden abordarse mediante sistemas integrados de soporte a decisiones espaciales (SDSS). A medida que los programas de malaria progresan desde el control hacia la eliminación, se vuelve crítica la necesidad de:

1. **Vigilancia de alta resolución basada en ubicación**
2. **Prevención dirigida y respuesta**
3. **Entrega efectiva de servicios en niveles óptimos de cobertura**

El paper documenta:
- Enfoques contemporáneos de mapeo de malaria (incidencia, endemicidad, hábitat vectorial)
- Historia del reconocimiento geográfico (GR) desde los 1950s hasta PDA/GPS/smartphones
- Un **framework conceptual SDSS** integrado con cuatro elementos:
  - Inputs multi-fuente (datos HIS, GR, capas GIS base, conocimiento experto)
  - Outputs automatizados (reportes tabulares, análisis estadístico/espacial, mapas)
  - Re-entrada cíclica de resultados de intervención
  - Conocimiento experto integrado en todas las etapas

**Casos de estudio:** Islas Salomón (Temotu) y Vanuatu (Isabel, Tafea) — 20.485 hogares, 90.292 personas.

**Limitaciones identificadas:**
- Poca investigación cuantificando beneficios del SDSS
- Desafíos IT (hardware, software, capacitación)
- Disponibilidad de datos GIS confiables
- Necesidad de capacidad operacional sostenida

---

## Relevancia para mal-data-climate

Este paper es el **framework de referencia** del proyecto MalariaSentinel (Centinela). El framework conceptual SDSS (Figura 2) informa directamente la arquitectura del sistema:

- La capa climática de mal-data-climate es el **componente de anticipación** que complementa al ABM del Centinela
- El producto "evolución del riesgo de hábitat a 24 meses" se integra como capa de entrada al SDSS
- La predicción de charcas se integra como capa de hábitat vectorial del SDSS
- El condicionamiento ENSO extiende el framework con capacidad interanual

**Relación con resumen_llm.md §1.1:** La idea de matrices de transición climáticas es la evolución cuantitativa del framework SDSS de Kelly et al. — donde ellos proponen "integrar datos espaciales", nosotros implementamos "predecir la evolución climática del hábitat" como insumo del SDSS.

---

## Archivos relacionados en MalariaSentinel
- `papers/spatial-analysis/MalariaEliminationWithSpatialDecisionSupportSystems.md` (texto completo)
- `papers/REFERENCES.md` (paper #9, tabla de referencias)
- `AGENTS.md` (referencia al framework SDSS)
