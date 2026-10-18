# Dixon & Coles (1991) — Double Poisson Correction for Low Counts

**Título:** A bivariate initial value distribution for Poisson processes with application to football match scores
**Autores:** J. A. Dixon, Stuart Coles
**Año:** 1991
**Revista:** Journal of the Royal Statistical Society. Series C (Applied Statistics), 44(1):73-82
**DOI:** [10.2307/2347701](https://doi.org/10.2307/2347701)
**Licencia:** JSTOR (fair use para investigación académica)

---

## Resumen

El modelo Dixon-Coles (DC) es una corrección a la doble Poisson para conteos bajos:

**Problema que resuelve:**
- La independencia Poisson falla en conteos bajos (0-0, 1-0, 0-1, 1-1)
- En fútbol: demasiados empates 0-0 y 1-0
- En clima: días secos consecutivos son más probables que la independencia Poisson

**Solución DC:**
- Corrección τ(ρ) a la doble Poisson para las celdas de conteo bajo
- ρ (parámetro de correlación) MLE acotado: [-0.25, 0.10]
- τ se calcula para cada combinación de conteos bajos

**Implementación en edgebet:** `models/dixon_coles.py` — corrección τ(ρ) vectorizada

---

## Transferencia a mal-data-climate

Dixon-Coles se traslada a la **dependencia en conteos bajos de días de lluvia**:

1. **Independencia Poisson falla para 0 lluvia:**
   - Un día seco→seco es más probable que la independencia Poisson
   - El modelo DC captura esta dependencia

2. **Extensión hurdle/zero-inflated:**
   - Para regiones Sahel/Burkina donde meses totalmente secos son comunes
   - λ_lluvia = Poisson(λ) × corrección DC para celdas de conteo bajo

3. **Pooling por bioma:**
   - ρ acotado con fallback a global si n < 60 por zona
   - Parámetro ρ por bioma con pooling jerárquico

4. **Mar-Co como alternativa:** (Torelli 2018) — dependencia suave exp(θ·f(i,j)) donde f(i,j) = −(i−j)²
   - Comparar DC vs Mar-Co OOS como hacen en edgebet

---

## Archivos relacionados en edgebet
- `models/dixon_coles.py` — implementación del modelo
- `models/mar_co_theta.py` — alternativa Mar-Co

---

## Notas de implementación

```python
# pseudo-código de DC para conteos de lluvia
def dixon_coles_correction(count_t, count_t1, rho):
    """
    Corrige la probabilidad conjunta Poisson independiente
    para conteos bajos de días de lluvia.
    """
    if count_t <= 1 and count_t1 <= 1:
        delta = rho * (count_t - count_t1) ** 2
        return exp(delta)  # multiplicador de corrección
    return 1.0  # sin corrección para conteos altos
```

El umbral biológico "≥7-14 días de agua estancada" se modela mejor con la distribución de longitudes de racha (Hurdle + DC), no con Poisson independiente.
