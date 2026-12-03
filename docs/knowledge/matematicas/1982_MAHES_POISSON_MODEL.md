# Modelo de Poisson jerárquico de Maher (1982)

> CLIMATE-002 — Pooling jerárquico de matrices de transición por bioma.

## 1. Problema

Se observan transiciones de estado (SECO → TRANSITORIO → HUMEDO) en $N$ celdas
geográficas agrupadas en $K=4$ biomas. Para cada celda $i$ se estima un lambda
observado $\hat{\lambda}_i$ (razón de transición). Con pocas observaciones por
celda, la estimación directa es inestable.

**Objetivo**: contraer los lambdas hacia el prior de bioma de forma
estadísticamente fundamentada.

## 2. Modelo jerárquico

### 2.1 Nivel celda

Cada celda $i$ tiene un bioma $b_i \in \{0,1,2,3\}$ y un lambda latente
$\theta_i$. Se observa $\hat{\lambda}_i \sim \text{logNormal}(\log \theta_i,
\sigma^2_\text{celda})$.

### 2.2 Nivel bioma

Los lambdas de un mismo bioma comparten una media. En log-scale:

$$\log \theta_i = \mu + \alpha_{b_i} + \gamma_i$$

donde:
- $\mu$: intercept global.
- $\alpha_k$: efecto del bioma $k$ (prior $N(0, \sigma^2_\text{bioma})$).
- $\gamma_i$: efecto residual de la celda (prior $N(0, \sigma^2_\text{celda})$).

### 2.3 Shrinkage

El estimador de Bayes (posterior mean) para la celda $i$ es una mezcla convexa:

$$\log \hat{\theta}_i = w_i \cdot \hat{\alpha}_{b_i} + (1 - w_i) \cdot \hat{\mu}$$

con factor de shrinkage:

$$w_i = \frac{\sigma^2_\text{bioma}}{\sigma^2_\text{celda} + \sigma^2_\text{bioma}}$$

- Si $\sigma^2_\text{celda} \to 0$ (observación precisa): $w_i \to 1$ (full local).
- Si $\sigma^2_\text{celda} \to \infty$ (observación ruidosa): $w_i \to 0$ (full global).

## 3. Estimación de parámetros

### 3.1 MLE por bioma

$$\hat{\alpha}_k = \frac{1}{n_k} \sum_{i:b_i=k} \log \hat{\lambda}_i - \hat{\mu}$$

### 3.2 Varianza observada

Para cada bioma $k$:

$$s^2_k = \frac{1}{n_k - 1} \sum_{i:b_i=k} (\log \hat{\lambda}_i - \hat{\alpha}_k - \hat{\mu})^2$$

### 3.3 Hyperparámetros

- $\sigma^2_\text{bioma}$: prior fijado (p.ej. 0.5²).
- $\sigma^2_\text{celda}$: varianza observada dentro del bioma.

## 4. Implementación

Clase `HierarchicalPool` en `mal_data_climate/ml/pooling.py`.

Métodos principales:
- `fit(lambdas_obs, biomas)`: estima parámetros y shrinkage.
- `predict(biomas)`: predice lambdas ajustados.
- `log_likelihood(lambdas_obs)`: log-verosimilitud.
- `shrinkage_summary()`: shrinkage medio por bioma.
- `to_dict()` / `from_dict()`: serialización.

## 5. Criterios de aceptación (CLIMATE-002)

1. **Matrices a nivel de bioma**: la estimación se hace por bioma, no por
   celda individual. → `fit()` agrupa por bioma.
2. **Corrección Maher**: $\lambda_i = \exp(\mu + \alpha_{b_i} + \gamma_i)$.
   Implementado en `predict()` como mezcla convexa en log-scale.
3. **Shrinkage dinámico**: el factor depende de la varianza observada, no es
   fijo. Calculado en `fit()` como $\sigma^2_\text{bioma} / (\sigma^2_\text{celda} + \sigma^2_\text{bioma})$.
4. **Documentación**: este fichero.

## 6. Relación con otros módulos

| Módulo | Rol |
|---|---|
| `transition_pool.py` | Pool persistente de observaciones (GLOBAL-005) |
| `climate_model.py` | Matrices de transición + modelo híbrido (CLIMATE-003) |
| `pooling.py` | Estimación jerárquica de lambdas (CLIMATE-002) |

El flujo es: observaciones → `TransitionPool` → matrices por bioma →
`HierarchicalPool` → lambdas ajustados → matrices finales.

## 7. Referencias

- Maher, W.J. (1982). *A model for the distribution and abundance of species*.
  Ecology, 63(6), 1950-1956.
- Robinson, G.K. (1991). That BLUP is a good thing. *Biometrics*, 47(3), 813-824.
- James, H., & Stein, C. (1961). Estimation with heterogeneity. *Proc. 4th
  Berkeley Symp. Math. Stat. Prob.*, 225-239.
