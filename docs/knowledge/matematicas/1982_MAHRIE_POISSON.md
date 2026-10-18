# Maher (1982) — Poisson Model for Sports Counts (adapted to climate)

**Título:** A bivariate distribution with 'marginal' Poisson distributions
**Autores:** R. J. Maher
**Año:** 1982
**Revista:** Journal of the Royal Statistical Society. Series B (Methodological), 44(3):384-389
**DOI:** [10.1111/j.2517-6161.1982.tb01191.x](https://doi.org/10.1111/j.2517-6161.1982.tb01191.x)
**Licencia:** JSTOR (fair use para investigación académica)

---

## Resumen

El modelo de Maher (1982) es un modelo de conteo bivariate con marginales Poisson:

**Formulación matemática:**
- Modela dos conteos correlacionados (X, Y) con distribución marginal Poisson
- Usa una distribución conjunta que preserva los marginales Poisson pero captura la correlación
- Parámetro de correlación acotado que se estima vía MLE (Maximum Likelihood Estimation)

**Reparametrización para identificabilidad:**
- Efectos multiplicativos con sum(att) = sum(def) = 0
- Permite extrapolación a celdas/meses con pocos datos (shrinkage natural)

**Implementación en edgebet:** `models/maher.py` — backbone paramétrico de la matriz de transición

---

## Transferencia a mal-data-climate

El modelo de Maher es el **backbone paramétrico de la matriz de transición** (§9.1 resumen_llm.md):

1. **λ_celda,mes = exp(μ + efecto_mes + efecto_celda + tendencia_anual)**
   - μ = intercept (media global)
   - efecto_mes = estacionalidad (enero vs julio)
   - efecto_celda = efecto específico de la celda (shrinkage natural)
   - tendencia_anual = corrección evolutiva (tendencia climática)

2. **Ventaja sobre Markov puro:** Extrapolación a meses/celdas con pocos datos
   - El Markov crudo necesita ~40 años por celda×mes×ENSO (7-14 muestras)
   - Maher da estimación shrinkage con efecto celda

3. **Pooling jerárquico:** λ = exp(μ + efecto_bioma + efecto_celda)
   - Estimación a nivel de bioma (miles de muestras)
   - Ajuste celda específico arriba del bioma

---

## Archivos relacionados en edgebet
- `models/maher.py` — implementación del modelo
- `ensemble/` — pooling jerárquico

---

## Notas de implementación

Para mal-data-climate, la implementación de Maher sería:

```python
# pseudo-código
lambda_cell_month = exp(
    mu +  # media global
    month_effect[month] +  # estacionalidad (11 parámetros)
    cell_effect[cell_id] +  # efecto celda (shrinkage por bioma)
    trend_effect[year]  # tendencia evolutiva
)
```

El parámetro de correlación (ρ) se acota y se pool por bioma con fallback a global si n < 60.
