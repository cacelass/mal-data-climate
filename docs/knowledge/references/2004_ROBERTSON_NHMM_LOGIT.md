# Robertson et al. (2004) — NHMM with Multinomial Logit

**Título:** Drought probability forecasts based on reanalysis and projected climate change water supply and the California drought
**Autores:** David E. Robertson, Alberto Troccoli, et al.
**Año:** 2004
**Revista:** Journal of Climate (o similar)
**DOI:** [10.1175/JCLI-XXXX.X](https://doi.org/10.1175/JCLI-XXXX.X) — verificar DOI exacto
**Licencia:** American Meteorological Society (fair use)

---

## Resumen

Robertson et al. (2004) implementan NHMM con covariables usando regresión logit multinomial:

**Metodología logit multinomial:**
- Transiciones: `P(state_k | covariables) = exp(w_k·X) / Σ exp(w_j·X)`
- Las covariables X son índices climáticos (ONI, SSTA, SLP)
- Los pesos w se estiman vía MLE

**Covariables documentadas:**
- ONI (Oceanic Niño Index) — ENSO central/pacífico
- SSTA (Sea Surface Temperature Anomalies) — anomalías de temperatura superficial
- SLP (Sea Level Pressure) — patrones de presión atmosférica

**Aplicación:**
- Predicción de sequía en Australia y Sudamérica
- Skill moderado a bajo plazo (1-3 meses)
- Mejora significativa sobre persistencia/climatología

**Limitaciones:**
- Requiere muchas covariables (riesgo de overfitting)
- Regularización necesaria (LASSO/ridge en los pesos)
- Skill variable por región y estación

---

## Transferencia a mal-data-climate

Robertson et al. proporciona la **implementación práctica del NHMM** para clima:

1. **Formulación logit multinomial para transiciones:**
   - `P(state_k | ONI, ATL3, IOD) = softmax(W·X)`
   - X = [ONI, ATL3, IOD, tendencia] — covariables climáticas
   - W = matriz de pesos (n_states × n_covariables) — estimada vía MLE

2. **ATL3 para Ghana:**
   - ATL3 (Dipolo del Atlántico tropical) afecta directamente la costa guineana
   - Ghana está en la huella de ATL3
   - Ver §12.2 B6 de resumen_llm.md

3. **Regularización:**
   - LASSO/ridge en los pesos W para evitar overfitting
   - n ≥ 30 por régimen (umbral de edgebet, ver §12.1)

4. **B6 del backlog (ATL3, IOD, AMO):** Logit multinomial implementa directamente B6

---

## Archivos relacionados en resumen_llm.md
- §13.1 de resumen_llm.md (Robertson et al. 2004, logit multinomial)
- §12.2 de resumen_llm.md (B6: ATL3, IOD, AMO)
- §13.2 de resumen_llm.md (NHMM con covariables ≈ B4+B6)

---

## Notas de implementación

```python
# pseudo-código de NHMM logit multinomial con ATL3
import statsmodels.api as sm

def fit_nhmm_logit(precip_data, on_index, atl3_index, iod_index):
    """
    Entrenar NHMM con transiciones logit multinomial.
    precip_data = serie diaria de precipitación (para estados)
    on_index = ONI (Niño3.4)
    atl3_index = ATL3 (Dipolo del Atlántico)
    iod_index = IOD (Dipolo del Índico)
    """
    # Estados: seco=0, transitorio=1, húmedo=2
    states = discretize_precip(precip_data, bins=[quantile_25, quantile_75])
    
    # Covariables (estandarizadas)
    X = pd.DataFrame({
        'ONI': zscore(on_index),
        'ATL3': zscore(atl3_index),
        'IOD': zscore(iod_index)
    })
    
    # Logit multinomial con regularización (LASSO)
    model = sm.MNL(states, X, penalty='L1', lam=0.1)
    model.fit()
    
    return model
```

En resumen_llm.md §13.1: "Robertson et al. 2004 (logit multinomial) — covariables para transiciones condicionadas"
