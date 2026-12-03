# No-Homogeneous Hidden Markov Model para precipitación (Hughes & Guttorp, 1994)

> CLIMATE-004 — HMM con estados latentes para capturar ciclos activo/break.

## 1. Referencia

Hughes, J. & Guttorp, P. (1994). *A class of hidden Markov models for simulating
daily precipitation*. Water Resources Research, 30(3), 839-846.
https://doi.org/10.1029/93WR02970

## 2. Motivación

Los modelos de lluvia diarios tradicionales (bins de precipitación, Markov de
orden 1 sobre estados observados) no capturan correctamente la estructura
temporal de los ciclos activo/break del monzón:

- Un Markov de orden 1 sobre bins (seco/húmedo) asume que la transición
  depende solo del estado actual, no del histórico.
- Los bins no distinguen entre "recién entró en húmedo" y "lleva 20 días
  húmedo" — ambos tienen la misma probabilidad de transición.
- Un HMM con estados latentes (p.ej., "monzón activo" vs "monzón break")
  captura la persistencia temporal intrínseca de estos regímenes.

## 3. Modelo

### 3.1 Estructura

- Estados latentes $Z_t \in \{1, \ldots, K\}$: regímenes climáticos
  (activo/break, dependiendo de $K$).
- Observaciones $X_t$: precipitación diaria (continua).
- Emisión: $X_t \mid Z_t = k \sim \text{Gaussian}(\mu_k, \sigma_k^2)$.
- Transición: $P(Z_{t+1} = j \mid Z_t = i) = A_{ij}$.
- Inicial: $P(Z_1 = i) = \pi_i$.

### 3.2 Estimación (Baum-Welch / EM)

1. **E-step**: Forward-Backward para calcular posteriors de estados.
2. **M-step**: Maximizar log-verosimilitud actualizando $\pi, A, \mu, \sigma$.

El algoritmo converge a un máximo local de la verosimilitud.

### 3.3 Decodificación (Viterbi)

El algoritmo de Viterbi encuentra la secuencia de estados latentes más
probable dada la secuencia de observaciones.

## 4. Implementación

Clase `HMM` en `mal_data_climate/ml/hmm.py`.

Métodos principales:
- `fit(observations, max_iter, random_state)`: Baum-Welch con forward-backward
  escalado para estabilidad numérica.
- `viterbi(observations)`: decodificación de estados latentes.
- `crps_by_state(observations, true_states)`: CRPS por estado y global.
- `compare_vs_markov(observations, true_states, n_states_markov)`: comparación
  OOS con Markov crudo (bins observados).

## 5. Criterios de aceptación (CLIMATE-004)

1. **HMM con 2-4 estados latentes**: implementado con $K$ configurable
   (default 3). `HMM(n_states=K)`.
2. **Estados capturan ciclos activo/break**: el modelo se entrena sobre datos
   con fases largas (sintéticos en tests) y la decodificación de Viterbi
   reproduce las transiciones entre fases mejor que un Markov crudo.
3. **Comparación OOS**: `crps_by_state` y `compare_vs_markov` miden CRPS del
   HMM vs Markov crudo en datos out-of-sample.
4. **Referencia**: este fichero.

## 6. Estabilidad numérica

El forward-backward se implementa con scaling por paso para evitar underflow
en las probabilidades acumuladas. Las emisiones Gaussiana se normalizan en
log-space.

## 7. Limitaciones

- La EM converge a un máximo local; la inicialización con percentiles ayuda
  pero no garantiza el óptimo global.
- La emisión Gaussiana no captura la distribución real de precipitación
  (que tiene un pico en 0). Para producción, considerar emisiones
  mixtas (point-mass + Gamma).
- No incorpora covariables exógenas (ENSO, teleconexiones) en las
  transiciones — eso requeriría un NHMM completo.

## 8. Relación con otros módulos

| Módulo | Rol |
|---|---|
| `markov2.py` | Markov de orden 2 (depende del estado observable) |
| `hmm.py` | HMM con estados latentes (captura patrones no observables) |
| `pooling.py` | Pooling jerárquico de parámetros por bioma |
| `climate_model.py` | Modelo híbrido (ML + matrices de transición) |

El HMM es una capa adicional sobre el modelo base: primero se decodifican
los estados latentes con Viterbi, luego se usan como predictores en el
modelo híbrido.
