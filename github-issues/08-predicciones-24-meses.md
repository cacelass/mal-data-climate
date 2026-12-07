# Problema Especial: Predicciones a 24 Meses — Incertidumbre ENSO

**Prioridad:** Alta | **Etiquetas:** `predicción`, `ENSO`, `incertidumbre`, `horizonte-largo`

## Problema Fundamental
La arquitectura contempla predicciones hasta 24 meses condicionadas por ENSO, **pero la fase ENSO futura no es conocida**.

No se puede usar una fase ENSO conocida y propagar matrices de transición como si se conociese su evolución durante 2 años.

## Acciones Requeridas
1. **Incorporar incertidumbre sobre ENSO**: modelar distribución de probabilidad de fases futuras
2. **Modelar probabilidades de transición entre fases ENSO** (matriz de transición histórica Niño→Niña→Neutral)
3. **Generar escenarios explícitos**:
   - Escenario El Niño (probabilidad p_Niño)
   - Escenario La Niña (probabilidad p_Niña)
   - Escenario Neutral (probabilidad p_Neutral)
4. **Incorporar incertidumbre de predicciones ENSO** (modelos dinámicos: NMME, Copernicus, IRI)
5. **Propagar incertidumbre hacia variables climáticas** (ensemble de ensembles)
6. **Mantener coherencia espacial entre miembros del ensemble** (no miembros independientes por celda)
7. **Evaluar rendimiento por horizonte**: 1-3m (meteorológico), 3-12m (estacional), 12-24m (proyección)
8. **Comparar contra climatología** en cada horizonte

## Distinción de Horizontes
| Horizonte | Rango | Predictibilidad | Evaluación |
|-----------|-------|-----------------|------------|
| Meteorológico | Días-semanas | Alta | RMSE, ACC |
| Estacional | 1-12 meses | Media (ENSO) | CRPS, Skill S |
| Proyección climática | 12-24 meses | Baja (tendencia + ENSO) | Skill vs climatología |

**No aplicar las mismas expectativas ni criterios a todos.**

## Criterios de Aceptación
- [ ] Modelo de transición de fases ENSO implementado y validado históricamente
- [ ] Generación de N escenarios ENSO con probabilidades
- [ ] Propagación a variables climáticas con coherencia espacial
- [ ] Evaluación por horizonte con skill vs climatología
- [ ] Documentación clara: "horizonte > 12m = proyección condicional, no predicción"

## Referencias
- Auditoría técnica §6
- Roadmap Fase 3
- Barnston et al. (2012) "Real-time ENSO predictions"
- Kirtman et al. (2014) "NMME"