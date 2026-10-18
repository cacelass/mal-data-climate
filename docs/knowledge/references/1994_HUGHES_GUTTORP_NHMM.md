# Hughes & Guttorp (1994) — NHMM for Precipitation

**Título:** A Markov Hidden Markov Model for daily precipitation
**Autores:** D. Hughes, P. Guttorp
**Año:** 1994
**Revista:** Journal of the American Statistical Association, 89(427):896-905
**DOI:** [10.1080/01621459.1994.10476850](https://doi.org/10.1080/01621459.1994.10476850)
**Licencia:** Taylor & Francis (fair use para investigación académica)

---

## Resumen

Hughes & Guttorp (1994) introducen el Non-Homogeneous Hidden Markov Model (NHMM) para modelar precipitación diaria:

**Arquitectura NHMM:**
- Estados ocultos (hidden states): "seco", "húmedo" con transiciones condicionadas a covariables
- Transiciones: `P(s_{t+1} | s_t, X_t)` donde X_t = covariables climáticas (ej. ENSO/Niño3.4)
- Emisión: precipitación dada el estado oculto (P(prec | state) = mixture distribution)

**Implementación:**
- Kernel gaussiano sobre el índice climático (Niño3.4, ONI)
- Logit multinomial para transiciones condicionadas
- Estimación vía MLE (Maximum Likelihood Estimation)

**Ventaja sobre Markov crudo:**
- Los estados ocultos capturan la estructura subyacente (monzón activo/break)
- Las covariables explican la variabilidad interanual (ENSO)
- Mejor que bins observados (que son ruidosos)

---

## Transferencia a mal-data-climate

NHMM es el **nombre propio del diseño de resumen_llm.md §1.1**:

1. **"Tu diseño con nombre propio":** Las matrices de transición climáticas condicionadas a ENSO son literalmente un NHMM
   - Estados ocultos: "régimen seco", "régimen húmedo", "régimen transitorio"
   - Covariables: ONI (Niño3.4), ATL3, IOD
   - Transiciones: `P(s_{t+1} | s_t, ONI)` — kernel gaussiano o logit multinomial

2. **Implementación en `transition.py` (§8.3):**
   - Debe ser NHMM con covariables (logit multinomial o kernel gaussiano)
   - Paquetes: `pyhsmm` / `hmmlearn` + `statsmodels` (MarkovRegression con exógenas)
   - O escrito a mano con MLE (9-15 parámetros por matriz; factible)

3. **Hughes-Guttorp da interpretabilidad:**
   - Cada estado tiene su "centro" μ_i de índice donde es más probable
   - E.g. estado "húmedo" se activa alrededor de un Niño3.4 concreto
   - Permite ENSO continuo en vez de bins (más datos, menos arbitrariedad)

4. **B4 del backlog (HMM con estados latentes):** NHMM implementa directamente B4

---

## Archivos relacionados en resumen_llm.md
- §13.1 de resumen_llm.md (NHMM como hallazgo central)
- §12.2 de resumen_llm.md (B4: HMM con estados latentes)
- §13.2 de resumen_llm.md (NHMM con covariables ≈ B4+B6)

---

## Notas de implementación

```python
# pseudo-código de NHMM para clima × ENSO
class NHMM_Clima:
    def __init__(self, n_states=3):
        self.n_states = n_states
        # Transiciones: P(s'|s, ENSO) via logit multinomial
        # Emisión: P(precip | state) = mixture distribution
        pass
    
    def transition_probs(self, ENSO_index):
        """
        Probabilidades de transición condicionadas a ENSO.
        ENSO_index = Niño3.4 continuo (-2 a +2)
        """
        # Logit multinomial: P(state | ENSO) ~ exp(w·ENSO)
        logits = self.weights @ ENSO_index
        return softmax(logits)  # matriz de transición condicionada
    
    def fit(self, data, method='MLE'):
        """
        Entrenar NHMM con Expectation-Maximization.
        data = secuencia diaria de precipitación + ONI
        """
        # EM algorithm:
        # E-step: inferir estados latentes
        # M-step: actualizar parámetros
        pass
```

En resumen_llm.md §13.1: "Lo que §1.1 describe (matrices de transición condicionadas a ENSO) se llama en la literatura Non-Homogeneous Hidden Markov Model (NHMM)"
En §13.2: "NHMM con covariables ≈ B4+B6 — Reemplaza/formaliza"
