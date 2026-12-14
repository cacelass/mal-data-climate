# ENSO a 24 meses: escenarios, no predicción (ENS-001)

Módulo: `mal_data_climate/ml/enso_scenarios.py` ·
Demo: `python -m mal_data_climate.ml.enso_scenarios --demo` (sintética, etiquetada)

## El problema

A 24 meses vista, la fase ENSO futura (El Niño / Neutral / La Niña) **no se
conoce**. El error clásico es propagar una fase como si fuera cierta —«dentro
de 18 meses habrá El Niño, luego la precipitación será X»—: produce un número
con aspecto preciso construido sobre una premisa falsa.

La alternativa que implementa este módulo es modelar la **incertidumbre de
fase** y propagar *escenarios*:

1. **Fase actual** desde el ONI (Niño ≥ +0.5, Niña ≤ −0.5, Neutral; umbrales
   configurables en `EnsoThresholds`).
2. **Matriz de transición** entre fases estimada de una serie histórica
   (conteo de transiciones + suavizado Dirichlet con pseudoconteos `alpha`
   por celda; `alpha=1` es Laplace. Una fila nunca observada queda uniforme
   en vez de indefinida). Función pura, filas validadas a sumar 1.
3. **N trayectorias de fases a 24 meses** (Monte Carlo, semilla fija) desde la
   fase actual encadenando la matriz. La incertidumbre se resume como
   **probabilidades de escenario**: fracción de trayectorias dominadas (fase
   modal) por Niño / Niña / Neutral.
4. **Ensemble de ensembles** hasta precipitación por celda/bioma:

   ```
   precip(miembro, celda, t) = climatología[bioma] × factor[bioma, fase_t]
                               × ruido_común(miembro, t) × ruido_celda(...)
   ```

   Hay varios miembros climáticos por cada trayectoria de fase. **Coherencia
   espacial**: dentro de un miembro, todas las celdas comparten la misma
   trayectoria de fase y el mismo factor temporal `ruido_común` (lognormal de
   media 1); el ruido por celda es pequeño e independiente. Por eso dos
   celdas del mismo miembro están fuertemente correlacionadas en el tiempo y
   dos celdas de miembros con trayectorias distintas, no (verificado por test).

## Horizontes: qué tipo de afirmación es cada una

| Horizonte | Régimen | Naturaleza de la afirmación |
|---|---|---|
| Días–~10 días | Meteorológico | Predicción: el estado atmosférico actual determina en gran parte el futuro cercano (caos acotado). |
| ~1–9 meses | Estacional | Predicción probabilística: el forzamiento oceánico (ENSO observado) modula probabilidades, no valores exactos. La «barrera de predictibilidad primaveral» (~6–9 meses) marca dónde la señal ENSO pierde anclaje. |
| >12–24 meses | Proyección condicional | **No es predicción.** La fase futura es desconocida; lo que se puede afirmar es «*si* el sistema evoluciona con esta dinámica, estos escenarios son plausibles con estas probabilidades». |

Por qué >12 meses no puede ser predicción: la persistencia de la fase actual
decae (cada mes, la cadena de Markov «olvida» el estado inicial), la barrera
primaveral rompe el enlace entre el ENSO presente y el de la próxima estación,
y a 24 meses la trayectoria concreta depende de transiciones que aún no han
ocurrido. El entregable honesto a ese plazo es una **distribución de
escenarios con sus probabilidades**, no un valor.

## Evaluación: el skill debe decaer

`evaluate_by_horizon` compara el ensemble con la climatología (forecast
puntual de referencia) en tres ventanas —1-3, 3-12 y 12-24 meses— con MAE de
la mediana y CRPS empírico (`E|X−y| − ½E|X−X'|`,
`skill = 1 − score_ensemble/score_climatología`). Con el fixture sintético
(verdad = El Niño persistente, misma física de propagación), el skill MAE
decae de forma monótona con el horizonte: a corto plazo la fase actual
todavía informa; a 12-24 meses el ensemble ya es casi climatología con
dispersión, y su mediana apenas bate (o pierde contra) el baseline. Ese
decaimiento no es un defecto del modelo: es la señal de que la incertidumbre
está bien puesta. Un skill que *no* decayera a 24 meses sería sospechoso de
fuga de información.

## Uso mínimo

```python
import numpy as np
from mal_data_climate.ml.enso_scenarios import (
    DEFAULT_BIOME_FACTORS,
    classify_enso_phases,
    estimate_transition_matrix,
    generate_phase_trajectories,
    propagate_precipitation,
    scenario_probabilities,
    EnsoPhase,
)

phases = classify_enso_phases(oni_histórico)  # códigos 0/1/2
matrix = estimate_transition_matrix(phases, alpha=1.0)  # Dirichlet
current = EnsoPhase.from_code(int(phases[-1]))
tray = generate_phase_trajectories(current, matrix, n_trajectories=500, seed=42)
scenario_probabilities(tray)  # {Niña: .., Neutral: .., Niño: ..}
ens = propagate_precipitation(tray, cell_biomes, climatology, DEFAULT_BIOME_FACTORS, seed=42)
ens.precipitation  # (miembros, celdas, 24 meses)
```

## Limitaciones (leer antes de creerse un número)

- **Tres fases es una simplificación gruesa.** Se pierde la amplitud del
  evento (un Niño +0.6 no es un +2.4), su duración y su estructura espacial;
  dos meses «El Niño» con el mismo factor de precipitación no lo son en la
  realidad.
- **Markov de orden 1 y sin memoria estacional.** La probabilidad de
  transición real depende del mes del año (barrera primaveral) y de la
  historia reciente; una matriz única todo-el-año es una media burda.
- **Factores por bioma ilustrativos.** `DEFAULT_BIOME_FACTORS` no está
  calibrado con datos; hay que estimarlos (regresión precipitación~fase por
  bioma) antes de cualquier uso operativo. Igual para el ruido lognormal:
  forma elegida por simplicidad, no por bondad estadística.
- **Sólo ENSO.** IOD, ATL3, AMO, MJO y forzamientos locales (ver
  `teleconnections.py`) también modulan la precipitación; ignorarlos
  infraestima la incertidumbre y puede sesgar los factores.
- **Estacionariedad.** La matriz se estima de «una serie histórica dada» y se
  asume constante; bajo cambio climático las frecuencias y persistencias
  pueden derivar.
- **Suavizado Dirichlet sensible con series cortas.** Con pocos años,
  `alpha` domina las celdas raras; documentar el valor usado al reportar.
- **Escenario dominante con empate** se resuelve por convención
  determinista (gana el primer estado en orden La Niña < Neutral < El Niño
  en `argmax`); en datos reales los empates con 24 meses son frecuentes y
  conviene mirar también la ocupación media por fase.
- **Skill sintético.** El decaimiento mostrado usa una verdad generada con
  el mismo modelo de propagación: demuestra coherencia interna, no skill
  real. La validación honesta exige hindcast con datos observados.
