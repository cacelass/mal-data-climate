# Formalización del modelo de hábitat (BM) para publicación

> Feature: `BM-003`. Complementa `references/04-abm.md` (contrato del ABM en C++)
> y `mal_data_climate/ml/climate_model.py`.

## 1. Notación

Sea $s \in \{0,1,2\}$ el estado latente de una depresión (celda del DEM):

- $s=0$: **SECO** — sin agua superficial.
- $s=1$: **TRANSITORIO** — agua presente < 7 días.
- $s=2$: **HUMEDO** — agua persistente ≥ 7–14 días (activación).

Sea $b \in \{0,1,2,3\}$ el bioma (asignación por celda; en código se pasa
como array, sin función de etiquetado Köppen implementada).

Sea $e \in \{0,1,2\}$ la fase ENSO (La Niña, Neutro, El Niño).

## 2. Estados y transiciones

La dinámica se modela como una cadena de Markov de orden 1 condicionada a
bioma y ENSO:

$$P(s_{t+1} = j \mid s_t = i, b, e) = M^{(b,e)}_{ij}$$

donde $M^{(b,e)}$ es una matriz $3 \times 3$ estocástica (filas suman 1).
Se construyen $3 \times 3 \times 4 = 36$ matrices (una por
`start_state × ENSO × biome`), cada una con 6 parámetros libres
(los otros 3 están determinados por la suma a 1 en cada fila).
Total: $36 \times 6 = 216$ parámetros.

Implementación: `MatrizTransicion` y `build_transition_matrices` en
`mal_data_climate/ml/climate_model.py`.

## 3. Etiquetado de estados

`label_states(precip_data, umbrales)` asigna estado por umbral de
precipitación: SECO si precip < umbral_bajo, HUMEDO si precip >= umbral_alto,
TRANSITORIO en caso contrario. No etiqueta biomas.

## 4. Priors y verosimilitud

- **Prior de bioma**: cuando una celda no tiene suficientes observaciones, se
  usa el prior del bioma con efecto local (pooling jerárquico de Maher).
- **Smoothing de Laplace**: filas vacías se inicializan uniformes (k=1).

Pooling: $\lambda = \exp(\mu + \text{efecto\_bioma} + \text{efecto\_celda})$,
implementado en `pooling_jerarquico()`. El factor de shrinking es
$\min(1.0, n\_transiciones / 500)$; si hay < 500 transiciones por bioma, los
efectos se contraen hacia el global.

No hay verosimilitud multinomial implementada; la estimación es por
frecuencias normalizadas (máxima verosimilitud empírica).

## 5. Supuestos

1. La activación de una depresión depende solo de su estado anterior, bioma
   y fase ENSO (Markov de orden 1).
2. Las ubicaciones de depresiones son estáticas (DEM no cambia en 2 años).
3. La lluvia mensual es un proxy del forzamiento; el criterio 7–14 días
   requiere balance hídrico (ETo + infiltración) no disponible aún.
4. Estacionariedad aproximada con corrección de tendencia lineal.

## 6. Identificabilidad

- Con < 500 transiciones por (bioma, ENSO), la matriz por celda no es
  estimable: se usa el prior de bioma (pooling jerárquico).
- Los estados TRANSITORIO y HUMEDO no son directamente observables sin
  balance hídrico; se infieren del proxy de lluvia.

## 7. Falsabilidad

El modelo se descartaría si:
- El skill CRPS del Monte Carlo (CLIMATE-003) es $S < 0.05$ (techo nulo).
- La matriz de transición no mejora sobre climatología en ninguna fase ENSO.
- Las depresiones (sinks) no se activan con mayor probabilidad que no-sinks.

## 8. Tabla ecuación → código

| Símbodo | Significado | Fichero / función |
|---|---|---|
| $M^{(b,e)}$ | Matriz de transición 3×3 (por start_state, ENSO, bioma) | `climate_model.py::MatrizTransicion`, `build_transition_matrices` |
| $\lambda$ | Factor de pooling | `climate_model.py::pooling_jerarquico` |
| $s$ | Estado latente | `climate_model.py::Estado` |
| $e$ | Fase ENSO | `climate_model.py::build_transition_matrices` (param `ensos`) |
| skill | $1 - \text{CRPS}_\text{modelo}/\text{CRPS}_\text{climatología}$ | `predictability.py` |

## 9. Discrepancias conocidas

- **Köppen no implementado**: no hay función de etiquetado de biomas en el
  código; el bioma se pasa como array externo.
- **Pooling aspiracional**: la fórmula de Maher usa un factor de shrinking
  fijo (`n_transiciones / 500`), no calculado de la varianza de los datos.
- **Sin verosimilitud multinomial**: la estimación es por frecuencias
  normalizadas (máxima verosimilitud empírica), no multinomial explícita.
- **Estimación por celda no implementada**: se usa el prior de bioma
  (GLOBAL-005).

## 10. Bibliografía

- Kelly et al. (2012) — SDSS para eliminación de malaria.
- Hughes & Guttorp — modelos Markov espaciales.
- Maher (1982) — pooling jerárquico.

## 11. Discrepancias con tutores

Ninguna registrada hasta la fecha. Se actualizará conforme llegue feedback.