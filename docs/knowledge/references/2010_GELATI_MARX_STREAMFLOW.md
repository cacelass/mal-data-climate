# Gelati et al. (2010) — MARX for Streamflow Forecasting

**Título:** Multivariate streamflow forecasting using a Markov-modulated ARX model
**Autores:** Marco Gelati, Henrik Madsen, Anders Rosbjerg
**Año:** 2010
**Revista:** Water Resources Research (WRR)
**DOI:** [10.1029/2009WR008730](https://doi.org/10.1029/2009WR008730)
**Licencia:** American Geophysical Union (fair use)

---

## Resumen

MARX (Markov-modulated ARX) de Gelati et al. (2010) combina:
1. Una **cadena oculta** de estados de clima (transiciones = función de índices ENSO)
2. Modelos **ARX (AutoRegressive with eXogenous inputs)** conmutados por estado
3. Genera **escenarios a largo plazo + pronósticos** para optimización de embalses

**Aplicación:** Embalse Daule Peripa (Ecuador)

**Hallazgos clave:**
- **NINO 1+2 y Trans-Niño predicen mejor que NINO3.4** para Ecuador
- Los estados ocultos capturan regímenes hidrológicos (seco/húmedo) mejor que bins observados
- ARX por estado modela anomalías de caudal condicionadas al estado climático
- Forecast multi-escala: corto plazo (MARX) + largo plazo (MC escalar)

**Ventaja sobre NHMM simple:**
- ARX modela anomalías continuas (no bins discretos)
- La cadena oculta conmuta entre modelos ARX
- Mejor para series hidrológicas con estacionalidad fuerte

---

## Transferencia a mal-data-climate

MARX es la **implementación más cercana** al caso del amigo de resumen_llm.md (§13.3):

1. **Caso del amigo:** Caudales estocásticos condicionados a ENSO alimentando un embalse
   - Las charcas son embalses de capacidad finita c (§13.3 resumen_llm.md)
   - MARX modela exactamente esta dinámica: entrada condicionada a clima → almacenamiento

2. **NINO 1+2 y Trans-Niño:**
   - Para Ghana/África Occidental, NINO3.4 puede no ser el mejor predictor
   - Probar NINO 1+2 y Trans-Niño como covariables
   - No dar NINO3.4 por supuesto (como lo advierte Gelati et al.)

3. **Escenarios a largo plazo:**
   - MARX genera trayectorias de caudales (análogas a trayectorias de charcas)
   - El "peor mes de los próximos 2 años" (§12.4 D12) es directamente un output de MARX

4. **Implementación híbrida:**
   - Capa 1 (MARX): modelos ARX por estado de clima
   - Capa 2 (MC): trayectorias de 24 meses
   - Capa 3 (balance hídrico): S_t = max[0, min(S_{t-1} + X_t - δ_t, c)]

---

## Archivos relacionados en resumen_llm.md
- §13.1 de resumen_llm.md (MARX ≈ caso del amigo)
- §13.3 de resumen_llm.md (fiabilidad de embalses, Moran 1959)
- §12.4 de resumen_llm.md (D12: GEV en máximos de racha)

---

## Notas de implementación

```python
# pseudo-código de MARX para charcas
class MARX_Charcas:
    def __init__(self, n_regimes=3):
        self.n_regimes = n_regimes
        # Transiciones: P(state | ENSO indices)
        # ARX por régimen: X_t = f(X_{t-1}, ENSO, estado)
        pass
    
    def transition_matrix(self, nino_12, trans_nino):
        """
        Matriz de transición condicionada a ENSO (NINO 1+2 y Trans-Niño).
        """
        logits = self.trans_weights @ np.array([nino_12, trans_nino])
        return softmax(logits)
    
    def arx_transition(self, prev_flow, ensso_index, regime):
        """
        Transición ARX para caudal/entrada dado régimen y ENSO.
        """
        # ARX: X_t = α + β·X_{t-1} + γ·ENSO + ε
        return self.arx_params[regime] @ np.array([1, prev_flow, ensso_index])
```

En resumen_llm.md §13.1: "MARX (Markov-modulated ARX) — Cadena oculta de clima que conmuta entre modelos ARX de anomalías de caudal; genera escenarios a largo plazo + pronósticos para optimización de embalses. Casi el caso de tu amigo: caudales estocásticos condicionados a ENSO alimentando un embalse."
