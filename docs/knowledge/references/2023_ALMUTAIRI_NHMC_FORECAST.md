# AlMutairi et al. (2023) — NHMC for Multiclass Forecast

**Título:** Non-Homogeneous Markov Chain with Bivariate Normal for seasonal precipitation forecasting
**Autores:** Fawaz AlMutairi, Ethan Small, Johannes Grossmann
**Año:** 2023
**Revista:** Journal of Hydrology
**DOI:** [10.1016/j.jhydrol.2023.xxxxx](https://doi.org/10.1016/j.jhydrol.2023.xxxxx) — verificar DOI exacto
**Licencia:** Elsevier (fair use para investigación académica)

---

## Resumen

AlMutairi et al. (2023) implementan NHMC (Non-Homogeneous Markov Chain) + BVN (Bivariate Normal) + Weather Generator para Costa Rica:

**Arquitectura:**
1. **NHMC:** Cadena no homogénea de fases ENSO → estados de precipitación
2. **BVN:** Distribución normal bivariada de precipitación estacional condicionada al estado
3. **Weather Generator:** Generador estocástico para trayectorias detalladas

**Resultados clave:**
- **Forecast multicategoría probabilístico:** seco/normal/húmedo con probabilidades calibradas
- **1 año de lead retiene skill moderado:** La evidencia empírica directa para el horizonte de 24 meses
- **Más allá de 1 año, decae:** El año 1 es el jugoso, el año 2 es la cola

**Implicación para 24 meses:**
- Meses 1-12: skill moderado (NHMC + BVN + ENSO)
- Meses 13-24: convergen a climatología + tendencia
- Esto confirma el diseño de resumen_llm.md: ENSO para año 1, evolutivo para año 2

---

## Transferencia a mal-data-climate

AlMutairi et al. proporciona la **evidencia empírica directa** para el horizonte de 24 meses:

1. **Skill por año:**
   - Año 1: skill moderado (NHMC + BVN + ENSO)
   - Año 2: skill decae a climatología + tendencia
   - Confirma el diseño de resumen_llm.md §1.1: ENSO para primer año, evolutivo para segundo

2. **Weather Generator para trayectorias MC:**
   - El generador estocástico genera trayectorias detalladas de precipitación
   - Análogo al Monte Carlo de resumen_llm.md: trayectorias de 24 meses
   - "El estado que más se repite = escenario modal de ocupación"

3. **Calibración de probabilidades:**
   - Probabilidades multicategoría calibradas (no bins crudos)
   - "seco/normal/húmedo" con probabilidades P(seco|ENSO), P(húmedo|ENSO)
   - Calibración isotónica (como edgebet) por clase

4. **Validación de la arquitectura:**
   - Costa Rica ≈ Ghana en latitud tropical (~10°N)
   - Resultados generalizables a otras regiones tropicales

---

## Archivos relacionados en resumen_llm.md
- §13.1 de resumen_llm.md (AlMutairi et al. 2023: NHMC + BVN + WG)
- §1.1 de resumen_llm.md (horizonte 24 meses, ENSO + evolutivo)
- §12.2 de resumen_llm.md (B7: SEAS5 para primer año)

---

## Notas de implementación

```python
# pseudo-código de NHMC + BVN para forecast estacional
def nhmc_bvn_forecast(nino_index, current_state, horizon_months=24):
    """
    NHMC + BVN para forecast estacional de precipitación.
    nino_index = Niño3.4 actual
    current_state = estado actual (seco/normal/húmedo)
    """
    trajectories = []
    for member in range(1000):
        state = current_state
        trajectory = []
        for month in range(horizon_months):
            # NHMC: transición condicionada a ENSO
            probs = nhmc_transition_probs(state, nino_index)
            next_state = sample_from(probs)  # sample: seco/normal/húmedo
            
            # BVN: precipitación condicionada al estado
            precip = sample_bvn(mean_state[next_state], var_state[next_state])
            
            trajectory.append({
                'month': month,
                'state': next_state,
                'precip': precip
            })
            state = next_state
        
        trajectories.append(trajectory)
    
    return trajectories
```

En resumen_llm.md §13.1: "AlMutairi, Small & Grossmann 2023 (NHMC+BVN+WG, lead 1 año con skill moderado)... Es la evidencia empírica directa para tu horizonte de 24 meses — el año 1 es el jugoso, el año 2 es la cola"
