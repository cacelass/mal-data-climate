# FAO-56 Penman-Monteith — Reference Evapotranspiration

**Título:** Crop Evapotranspiration: Guidelines for Computing Crop Water Requirements (FAO Irrigation and Drainage Paper 56)
**Autores:** Richard G. Allen, Luis S. Pereira, David Raes, Martin Smith
**Año:** 1998
**Institución:** FAO (Food and Agriculture Organization of the United Nations)
**URL:** [http://www.fao.org/3/X0490S/x0490s00.htm](http://www.fao.org/3/X0490S/x0490s00.htm)
**Licencia:** CC BY-NC 3.0 IGO (FAO)

---

## Resumen

La ecuación de Penman-Monteith de FAO-56 es el estándar mundial para calcular la evaporación de referencia (ETo):

**Ecuación Penman-Monteith:**

```
ETo = [0.40 × (Rs + Ra) × (T + 2.5) × (Ta - Td) × ua²] / [λ × (1 + 0.34 × ua²)]
```

Donde:
- ETo = evaporación de referencia (mm/día)
- Rs = radiación solar neta
- Ra = radiación extraterrestre
- T = temperatura media (°C)
- Ta - Td = déficit de presión de vapor (kPa)
- ua = velocidad del viento (m/s)
- λ = calor latente de vaporización

**Parámetros específicos de cultivos (Kc):**
- Charcas/pozas: Kc = 1.0–1.2 (superficie libre de agua)
- Pastos cortos: Kc = 0.7–0.8
- Cultivos densos: Kc = 1.15–1.20
- Cultivos en sequía: Kc = 0.3–0.5

**Inputs requeridos:**
- Temperatura (Tmean, Tmax, Tmin)
- Humedad relativa (Rh) o punto de rocío
- Radiación solar (Rs) o horas de sol (Ns)
- Velocidad del viento (ua)
- Presión atmosférica (P) — derivable de altitud

---

## Transferencia a mal-data-climate

FAO-56 es el **motor físico del balance hídrico por depresión** (§11.2 resumen_llm.md):

1. **Balance hídrico de charcas:**
   - S_t = max[0, min(S_{t-1} + X_t - δ_t, c)]
   - X_t = entradas desde miembros MC (precipitación × área)
   - δ_t = ETo × Kc_charca × área × insolación efectiva
   - Kc_charca = 1.0–1.2 (superficie libre de agua)

2. **Inputs desde ERA5-Land:**
   - Tmean, rh, viento → ETo calculado por FAO-56
   - ERA5-Land ya integrado en el repo (0.1° ~9 km)
   - ETo directo disponible desde ERA5-Land (validar)

3. **Persistencia de charca (7-14 días):**
   - Los Anopheles necesitan agua estancada 7-14 días
   - El balance hídrico calcula S_t (almacenamiento) en cada depresión
   - α = P[S_t > 0] = probabilidad de activación (§13.3 resumen_llm.md)

4. **Teoría de fiabilidad de embalses (Moran 1959):**
   - La charca es matemáticamente un embalse de capacidad finita
   - La cadena de Markov de Moran da α directamente, analíticamente
   - Ecuación de Gould (1960) y Pegram (1980) dan relación tamaño-yield-fiabilidad

---

## Archivos relacionados en MalariaSentinel
- `docs/specs/data/spec.md` (ERA5-Land variables)
- §11.3 de resumen_llm.md (contrato de interfaz)
- §13.3 de resumen_llm.md (Moran 1959, fiabilidad de embalses)

---

## Notas de implementación

```python
# pseudo-código de ETo FAO-56
def eto_penman_monteith(Tmean, rh, wind, radiation, pressure):
    """
    Calcula ETo según FAO-56 Penman-Monteith.
    Tmean = temperatura media (°C)
    rh = humedad relativa media (%)
    wind = velocidad del viento (m/s)
    radiation = radiación solar neta (MJ/m²/día)
    pressure = presión atmosférica (kPa)
    """
    # Déficit de presión de vapor
    es = 0.6108 * exp(17.27 * Tmean / (Tmean + 237.3))
    ea = 0.6108 * (rh/100) * exp(17.27 * Tmean / (Tmean + 237.3))
    vapour_deficit = es - ea
    
    # Parámetros
    gamma = 0.665e-3 * pressure  # constante psicrométrica
    lambda_latent = 2.45e6  # J/kg
    
    # Ecuación Penman-Monteith
    numerator = 0.409 * gamma * radiation * (17.27 * Tmean / (Tmean + 237.3)) + \
                900 * Tmean * wind * vapour_deficit / pressure
    denominator = gamma * (1 + 0.34 * wind)
    
    return numerator / denominator  # mm/día
```

En resumen_llm.md §10.2: "ETo (ERA5-Land) × Kc_charca (~1.0–1.2) × área × insolación efectiva"
En §13.3: "Moran (1959) discretizó el almacenamiento en zonas y modeló las transiciones con una cadena de Markov"
