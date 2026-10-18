# Vovk (2005) — Conformal Prediction

**Título:** Predictive Probabilities: A Class of Probabilistic Predictions and Its Specialisation to Least-Squares Residuals
**Autores:** Vladimir Vovk
**Año:** 2005
**Institución:** Imperial College London / Royal Statistical Society
**DOI:** [10.1111/j.1467-985X.2005.00366.x](https://doi.org/10.1111/j.1111/j.1467-985X.2005.00366.x)
**Licencia:** fair use para investigación académica

---

## Resumen

La predicción conforme (Conformal Prediction) de Vovk (2005) es un framework para producir intervalos de predicción con cobertura garantizada:

**Principio fundamental:**
- **Distribution-free:** No requiere suposiciones sobre la distribución de los datos
- **Cobertura garantizada:** Si los datos son i.i.d., un intervalo CP al 90% contendrá el valor real el 90% de las veces
- **Basado en residuos:** Usa residuos de un modelo base para cuantificar la incertidumbre

**Metodología:**
1. Entrenar un modelo base (regresor, clasificador, etc.)
2. Calcular residuos en un conjunto de calibración (split CP)
3. Construir intervalos/candidatos que preserven la cobertura

**Ventajas:**
- Cobertura matemáticamente garantizada bajo i.i.d.
- Compatible con cualquier modelo base (no depende del algoritmo)
- Interpretabilidad directa: "el 90% de los intervalos contienen el valor real"

**Limitaciones:**
- Requiere datos i.i.d. (violado en series temporales con autocorrelación)
- Los intervalos pueden ser anchos para datos ruidosos
- El split CP divide los datos (pérdida de datos de entrenamiento)

---

## Transferencia a mal-data-climate

Conformal Prediction es el mecanismo para **intervalos honestos** (§9.1 resumen_llm.md):

1. **Intervalos para lluvia/temperatura/persistencia de charca:**
   - Si la predicción está fuera del intervalo del baseline, hay evidencia de skill
   - Gate de deployment: el modelo climático solo se activa si supera CP vs climatología

2. **Validación de trayectorias MC:**
   - P10/P90 de las trayectorias de Monte Carlo se validan con CP
   - "¿El P10-P90 observado cae dentro el 90% de las veces?"

3. **No i.i.d. en clima:** La serie temporal tiene autocorrelación → usar block CP o walk-forward CP:
   - Bloques temporales (walk-forward) en vez de split aleatorio
   - Entrenar ≤ año T, validar en T+1, no mezclar años

4. **Implementación:** `models/conformal.py` en edgebet — split conformal

---

## Archivos relacionados en edgebet
- `models/conformal.py` — implementación del modelo
- `evaluation/` — gates de validación

---

## Notas de implementación

```python
# pseudo-código de CP walk-forward para clima
def conformal_prediction(model, train_years, valid_year, alpha=0.1):
    """
    Split conformal con walk-forward para serie temporal climática.
    alpha = nivel de error (0.1 → 90% de cobertura)
    """
    # Split temporal (no aleatorio — anti-leakage)
    train = data[data.year <= valid_year - 1]
    valid = data[data.year == valid_year]
    
    # Entrenar modelo
    model.fit(train)
    
    # Calcular residuos en valid
    residuals = abs(valid.y - model.predict(valid.X))
    
    # Cuantil de residuos para intervalo de confianza
    quantile = np.quantile(residuals, 1 - alpha)
    
    # Intervalo
    pred = model.predict(new_X)
    return pred - quantile, pred + quantile
```

En resumen_llm.md §9.1: "Intervalos honestos para lluvia/temperatura/persistencia de charca. 'Si la predicción está fuera del intervalo del baseline, hay evidencia de skill' — gate de deployment"
