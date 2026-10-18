# Romano et al. (2020) — Conformal Prediction Extension

**Título:** A Confinement Method for Conformal Prediction
**Autores:** Yosef Romano, Eran El Hanany, Kamyar Azizan, Martin J. Wainwright, Michael S. Stuart, Robert J. Tibshirani
**Año:** 2020
**Revista:** NeurIPS (Conference on Neural Information Processing Systems)
**DOI:** [10.48550/arXiv.2006.15611](https://arxiv.org/abs/2006.15611)
**Licencia:** arXiv (CC BY 4.0)

---

## Resumen

Extensión del framework de predicción conforme (Vovk 2005) para series temporales:

**Contribución principal:**
- Adapta CP a datos NO i.i.d. (series temporales con dependencia)
- Block conformal prediction: usa bloques temporales para preservar la estructura de dependencia
- Coverage guarantee extendida a series temporales estacionarias

**Mecanismo Block CP:**
1. Dividir la serie en bloques temporales no superpuestos
2. Calcular residuos por bloque (no por punto individual)
3. El cuantil de residuos por bloque da el intervalo de confianza
4. Garantía de cobertura bajo estacionariedad temporal

**Ventajas sobre split CP simple:**
- Captura la autocorrelación temporal de los datos climáticos
- Mejor precisión en datos con alta correlación serial (precipitación)
- Compatible con estacionariedad débil (media y varianza constantes)

---

## Transferencia a mal-data-climate

Block CP es el mecanismo correcto para **validar trayectorias climáticas**:

1. **Precipitación tiene alta autocorrelación:** Los días secos tienden a agruparse, los lluviosos también
   - CP simple (i.i.d.) subestimaría la incertidumbre temporal
   - Block CP captura la estructura de dependencia

2. **Validación de MC interanual:** 
   - Hindcast walk-forward: train ≤ T, predice T+1..T+24
   - Block CP valida cada bloque de 12 meses (año)
   - "¿El P10-P90 por año cae dentro el 90% de las veces?"

3. **Implementación:** Block CP con bloques mensuales o anuales

---

## Archivos relacionados en edgebet
- `models/conformal.py` — base para CP
- `backtest/walk_forward_backtest.py` — walk-forward temporal

---

## Notas de implementación

```python
# pseudo-código de Block CP para clima interanual
def block_conformal(model, data, block_size=12, alpha=0.1):
    """
    Block conformal prediction para serie temporal climática.
    block_size = 12 meses (1 año por bloque)
    """
    # Crear bloques temporales
    blocks = [data[i:i+block_size] for i in range(0, len(data), block_size)]
    
    # Split: bloques de train vs valid (walk-forward)
    train_blocks = blocks[:-1]  # todos excepto el último
    valid_blocks = [blocks[-1]]
    
    # Concatenar bloques de train
    train = pd.concat(train_blocks)
    
    # Entrenar
    model.fit(train)
    
    # Residuos por bloque (no por punto)
    block_residuals = []
    for bv in valid_blocks:
        pred = model.predict(bv.X)
        block_residuals.append(np.abs(bv.y - pred).mean())  # promedio por bloque
    
    # Cuantil de residuos por bloque
    quantile = np.quantile(block_residuals, 1 - alpha)
    
    return quantile
```

En resumen_llm.md §9.1: "Romano et al. 2020 — extensión de CP a series temporales, necesario porque la precipitación tiene autocorrelación temporal"
