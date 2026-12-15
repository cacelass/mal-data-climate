# SEAS5-BCSD: el dinámico corregido (0-6 m) + Markov×ENSO (7-24 m) (CLIMATE-015)

Módulo: `mal_data_climate/ml/seas5_bcsd.py` ·
Demo: `uv run python -m mal_data_climate.ml.seas5_bcsd --demo` (sintética, etiquetada) ·
Sonda de acceso (manual, red acotada): `--probe-wdcc`

## Qué es el SEAS5-BCSD

Weber et al. (2026, *ESSD* 18:5259, DOI 10.5194/essd-18-5259-2026) publican en
el WDCC (DOI 10.26050/WDCC/SEAS5-BCSD) el SEAS5 de ECMWF tras corrección de
sesgo y desagregación espacial (*bias-corrected and spatial disaggregation*,
BCSD): resolución 0,25°, paso mensual, periodo 1981-2024, con **25 miembros en
hindcast y 51 en operativo**, y leads de hasta ~7 meses. Es un producto
pensado como referencia a largo plazo para el sector del agua en regiones
semiáridas.

El dato que motiva esta feature: el SEAS5 **crudo** tiene CRPSS negativo en
África (peor que la climatología), pero tras la corrección BCSD supera a la
climatología en el mes inicial (LM0) y es positivo en el 69,7 % de las celdas
en LM1-3. Es decir, la corrección no es cosmética: cambia el signo del skill
en la región que nos ocupa. En la misma línea, Atiah (2025) encuentra que
SEAS5.1 supera a CFSv2 en la región.

Consecuencia para el diseño: el componente dinámico útil es el **BCSD**, no
el SEAS5 crudo, y solo hasta el lead 6. Más allá, el forzamiento oceánico
conocido ya no ancla el pronóstico (barrera primaveral) y el componente que
queda es el estadístico Markov×ENSO de ENS-001 (`ml/enso_scenarios.py`),
que a 7-24 meses produce escenarios con probabilidades, no predicciones.

## Intento de descarga real (literal, 2026-12-15)

Se intentó primero, antes de escribir una línea de fixture:

- `https://doi.org/10.26050/WDCC/SEAS5-BCSD` redirige (302) a la landing del
  WDCC, que responde HTTP 200 sin sesión, pero declara incrustado en la
  página:

  ```
  "downloadInfo":null
  "permission":"Please login to check permission and download options"
  ```

- Una URL de API adivinada sin autenticar
  (`https://www.wdc-climate.de/api/v1/entries/SEAS5-BCSD`) devuelve HTTP 404.

- La sonda reproducible del módulo (`--probe-wdcc`, GET acotado de la
  landing buscando ese marcador) devuelve literalmente:

  ```
  WDCC requiere login para descargar (https://www.wdc-climate.de/ui/entry?acronym=SEAS5-BCSD, HTTP 200): 'Please login to check permission and download options' (downloadInfo=null sin sesión)
  ```

Conclusión: **no hay descarga anónima** de una variable/mes/región pequeña;
hace falta registro/credenciales en el WDCC. Se trabajó por tanto con una
fixture sintética etiquetada (`SYNTHETIC_FIXTURE`) que imita la estructura
BCSD — (casos × miembros × leads 0-6 × celdas), 25 miembros como el
hindcast real — y la interfaz consume arrays NumPy, así que el día que haya
acceso los arrays BCSD reales entran **sin cambiar una línea** (ver
«enchufar el dataset real»). La descarga intentada queda en el modo manual
`--probe-wdcc`; ni `--demo` ni los tests tocan la red.

## Por qué no se reimplementa la corrección BCSD

- **Es el producto, no un detalle nuestro.** La corrección de sesgo por
  cuantil + desagregación estadística de Weber et al. está validada y
  publicada con DOI propio; reimplementarla aquí produciría un tercer
  sesgado-aproximado que nadie ha verificado contra ERA5/observaciones.
- **Cambiaría el signo del skill que buscamos.** Si nuestra versión casera
  de la corrección se desvía de la publicada, heredamos el CRPSS negativo
  del SEAS5 crudo en África sin saberlo.
- **Coste/beneficio.** El valor de CLIMATE-015 es la fusión con ENS-001 y el
  gate por bioma×lead, no repetir un pipeline de corrección que ya está
  publicado y accesible (con registro) en el WDCC.

Lo que sí hace este módulo es tratar el BCSD como caja negra verificable:
consume sus miembros y los somete al mismo gate OOS que a cualquier otro
pronóstico. Si el BCSD real no bate a la climatología en un bioma×lead
concreto, el gate lo degrada igual — la confianza no se presume, se mide.

## La fusión: λ por bioma + gate por bioma×lead

```
lead 0     : BCSD puro              (ENS-001 no tiene contrapartida en el mes 0)
leads 1-6  : λ_bioma · BCSD + (1−λ_bioma) · Markov×ENSO   (miembro m ↔ m mod M_markov)
leads 7-24 : Markov×ENSO (ENS-001) puro
cualquier lead con CRPSS OOS ≤ 0 (o sin estimación): degrada a climatología
```

- **λ por bioma, OOS, grid simple.** `estimate_lambda_by_biome` barre
  λ ∈ {0, 0.1, …, 1} (peso del dinámico), como CLIMATE-007, minimizando el
  CRPS empírico de los hindcasts fusionados sobre los leads en solape (1-6),
  por separado para las celdas de cada bioma. En empate gana el λ menor.
- **Gate en código, no en prosa.** `BiomeLeadGate.allows(bioma, lead)` es
  `CRPSS > 0` y finito; ausente/≤0/NaN ⇒ no pasa. `fuse_bcsd_markov` aplica
  el gate a cada bioma×lead: donde no pasa, el ensemble sale constante igual
  a la climatología de la celda y el lead queda registrado en
  `degraded_leads_by_biome`. Sin evidencia de skill se emite climatología,
  no una foto fija con aspecto de predicción.
- **El CRPSS del gate es el del producto fusionado** (sin gate),
  calculado por `fused_hindcast_crpss` sobre los hindcasts OOS leads 0-24;
  degradar antes de medir contaminaría la medición.
- **CRPSS con climatología puntual como referencia** (convención ya usada
  en ENS-001: `1 − CRPS_ens/MAE_clim`). Es más permisiva que un CRPSS contra
  ensemble climatológico; ver limitaciones.

## Activación (activation): la segunda variable del backlog

El CRPSS de precipitación no basta: el backlog de CLIMATE-015 exige también
el **CRPSS de activación**. Definición única en todo el módulo (no se
reimplementa ninguna otra):

> **Un mes/celda está activado si su precipitación mensual supera (≥) el
> umbral de activación de su bioma.** La probabilidad de activación de un
> ensemble es la fracción de miembros que superan el umbral.

Umbrales por defecto (`DEFAULT_ACTIVATION_THRESHOLDS_MM`, mm/mes,
**ilustrativos** — con datos reales deben recalibrarse, p. ej. como cuantil
de la climatología observada):

| bioma | umbral de activación |
|---|---|
| savanna | ≥ 100 mm/mes |
| semi_arid | ≥ 50 mm/mes |
| rainforest | ≥ 200 mm/mes |

- **CRPSS de activación = Brier skill Bernoulli.** `activation_crpss` es
  `1 − BS/BS_clim` con `BS = media((p−o)²)`; para un evento Bernoulli el
  CRPS se reduce exactamente al Brier score, así que es el CRPSS de la
  variable dicotómica activación/no-activación. La referencia es la
  **climatología de activación**: frecuencia observada de meses activados
  por bioma×lead en el pool de observaciones del hindcast
  (`activation_climatology_by_biome_lead`).
- **Mismo gate, tabla propia.** El gate de activación es un
  `BiomeLeadGate` construido desde la tabla de CRPSS de activación del
  fusionado (`fused_activation_crpss`, leads 0-24), igual que el de
  precipitación pero **independiente**: una variable puede degradar donde
  la otra no (y en la fixture ocurre). Donde el CRPSS de activación ≤ 0,
  `activation_forecast` sustituye la probabilidad por la climatológica de
  activación del bioma×lead y registra el lead en
  `degraded_leads_by_biome`. Sin climatología de activación para degradar,
  lanza error: degradar a un número inventado sería peor que fallar.
- **De dónde sale:** solo de los miembros de precipitación (BCSD, fusionado
  o Markov, misma interfaz). Activación ≠ precipitación media: un ensemble
  puede tener buen CRPSS continuo y mala probabilidad de superar el umbral
  (p. ej. sesgo en la cola alta), y viceversa. Por eso el backlog pide
  ambas curvas por separado.

## Resultados sobre la fixture (SINTÉTICOS — no demuestran skill real)

Salida literal de `--demo` (semilla 42; 24 casos × 25 miembros BCSD ×
6 celdas). La fixture está diseñada para que el skill decaiga con el lead
—σ BCSD creciente, más rápido en `semi_arid`; componente Markov con señal
decreciente y sesgo creciente— y ejercite así el gate. Estos números
describen la fixture, **no** el SEAS5-BCSD real:

CRPSS de precipitación BCSD por bioma×lead (leads 0-6):

| bioma | L0 | L1 | L2 | L3 | L4 | L5 | L6 |
|---|---|---|---|---|---|---|---|
| savanna | 0.80 | 0.79 | 0.75 | 0.69 | 0.59 | 0.54 | 0.52 |
| semi_arid | 0.78 | 0.68 | 0.56 | 0.37 | 0.10 | 0.04 | **-0.37** |
| rainforest | 0.80 | 0.81 | 0.76 | 0.70 | 0.65 | 0.65 | 0.56 |

CRPSS de **activación** BCSD por bioma×lead (leads 0-6; umbrales savanna
≥100, semi_arid ≥50, rainforest ≥200 mm/mes):

| bioma | L0 | L1 | L2 | L3 | L4 | L5 | L6 |
|---|---|---|---|---|---|---|---|
| savanna | 0.71 | 0.75 | 0.76 | 0.62 | 0.45 | 0.43 | 0.42 |
| semi_arid | 0.74 | 0.66 | 0.51 | 0.39 | 0.25 | 0.16 | 0.14 |
| rainforest | 0.73 | 0.86 | 0.77 | 0.67 | 0.44 | 0.58 | 0.42 |

λ OOS por bioma: savanna 0.7 · semi_arid 0.3 · rainforest 0.8.

CRPSS de precipitación del fusionado (sin gate) en leads clave:

| bioma | L0 | L3 | L6 | L12 | L24 |
|---|---|---|---|---|---|
| savanna | 0.80 | 0.75 | 0.62 | 0.11 | **-0.33** |
| semi_arid | 0.78 | 0.56 | 0.32 | 0.13 | **-0.38** |
| rainforest | 0.80 | 0.73 | 0.65 | 0.05 | **-0.33** |

CRPSS de **activación** del fusionado (sin gate) en leads clave:

| bioma | L0 | L3 | L6 | L12 | L24 |
|---|---|---|---|---|---|
| savanna | 0.71 | 0.66 | 0.45 | **-0.43** | **-1.48** |
| semi_arid | 0.74 | 0.40 | 0.08 | **-0.10** | **-0.28** |
| rainforest | 0.73 | 0.69 | 0.50 | **-0.36** | **-0.90** |

Gate de precipitación resultante: ningún lead 0-6 degradado en ningún bioma
(la mezcla con λ moderado rescata incluso el L6 de `semi_arid`), pero los
leads largos del componente Markov se degradan a climatología: savanna 14,
16, 18, 19, 21-24; semi_arid 14, 16-19, 21-24; rainforest 14, 16-18, 21-24.

Gate de **activación** resultante (distinto, por variable): degrada mucho
antes — savanna: 7 y 10-24; semi_arid: 11-24; rainforest: 9, 10 y 11-24.
En L12, por ejemplo, la precipitación
fusionada aún bate a la climatología (0.11/0.13/0.05) pero su probabilidad
de activación no: los dos gates no son intercambiables.

El patrón cualitativo (decaimiento con el lead, cruce a cero antes en el
bioma menos predecible, degradación temprana del tramo estadístico) es lo
que el diseño busca ejercitar; las cifras concretas son de la fixture.

## Uso mínimo

```python
import numpy as np
from mal_data_climate.ml.seas5_bcsd import (
    BiomeLeadGate, crpss_by_biome_lead, fuse_bcsd_markov,
    fused_hindcast_crpss, markov_enso_precipitation, EnsoPhase,
)

# Hindcasts OOS ya en arrays: BCSD (casos, miembros, leads 0..6, celdas),
# Markov (casos, miembros, leads 1..24, celdas), obs (casos, leads 0..24, celdas).
lambdas, fused_table, _ = fused_hindcast_crpss(bcsd_cases, markov_cases, obs_full, clim_per_cell, cell_biomes)
gate = BiomeLeadGate(fused_table)

# Operativo: BCSD real (p. ej. 51 miembros) + Markov×ENSO ENS-001.
markov_op = markov_enso_precipitation(EnsoPhase.NEUTRAL, transition, cell_biomes, clim_by_biome, seed=42)
fused = fuse_bcsd_markov(bcsd_operativo, markov_op, cell_biomes, clim_per_cell, lambdas, gate)
fused.ensemble                      # (miembros BCSD, leads 0..24, celdas)
fused.degraded_leads_by_biome      # leads degradados a climatología por bioma

# Activación (activation): probabilidad de mes húmedo por encima del umbral
# del bioma, con su propio gate desde el CRPSS de activación del fusionado.
from mal_data_climate.ml.seas5_bcsd import activation_forecast, fused_activation_crpss

_l, act_table, clim_act, _fc = fused_activation_crpss(
    bcsd_cases, markov_cases, obs_full, clim_per_cell, cell_biomes  # umbrales por defecto, mm/mes
)
act = activation_forecast(fused.ensemble, cell_biomes, gate=BiomeLeadGate(act_table), climatology_activation=clim_act)
act.probabilities                     # (leads 0..24, celdas), ya gateadas
act.degraded_leads_by_biome           # leads de activación degradados a su climatología
```

## Enchufar el dataset real cuando haya acceso

1. **Registro en el WDCC** con la cuenta del proyecto y descarga acotada
   (una variable, p. ej. precipitación; el periodo/región mínimos viables).
   Guardar los NetCDF bajo `data/` sin tocar los loaders existentes.
2. **Lectura a arrays** con la herramienta habitual del proyecto (xarray si
   está disponible en el entorno): transponer cada fichero a
   `(member, lead, cell)` con leads 0..6 para el BCSD y remapear las celdas
   de la parrilla 0,25° a las celdas/biomas del proyecto. Enmascarar los
   valores de relleno (NaN) **antes** de llamar: el módulo valida finitud y
   falla en voz alta en vez de propagar NaNs.
3. **Hindcast OOS**: construir casos `(caso, miembro, lead, celda)` con el
   BCSD 1981-2024 (25 miembros) y observaciones independientes del mismo
   periodo; el Markov×ENSO hindcast se genera con ENS-001 por caso.
4. **λ y gates desde `fused_hindcast_crpss` / `fused_activation_crpss`**
   (sin tocar código) y, solo entonces, hablar de skill real: curvas
   CRPSS de precipitación **y de activación** (lead 0-6, bioma) del BCSD
   sobre hindcasts observados, comparables con el 69,7 % de celdas LM1-3 de
   Weber et al. Antes, recalibrar los umbrales de activación por bioma con
   la climatología observada real y fijar la climatología de activación
   con un periodo de referencia que no incluya los casos evaluados.
5. **Operativo**: los 51 miembros entran tal cual en `fuse_bcsd_markov`;
   el nº de miembros del producto fusionado es el del BCSD de entrada.

Ningún paso requiere cambiar la interfaz: los arrays son el contrato.

## Limitaciones (leer antes de creerse un número)

- **Skill sintético.** Todo lo ejecutado aquí usa la fixture etiquetada:
  demuestra coherencia interna (decaimiento, λ, gate), no skill del
  SEAS5-BCSD. La validación honesta exige el paso 3-4 anterior con
  observaciones reales.
- **CRPSS contra climatología puntual.** La referencia es el forecast
  determinista = climatología (su CRPS = su MAE), convención heredada de
  ENS-001 en este repo. Un ensemble climatológico como referencia haría el
  CRPSS más exigente y probablemente movería el punto de cruce a cero a
  leads más cortos. Antes de usar el gate operativamente con datos reales
  hay que fijar la referencia con criterio (la de Weber et al. o una
  climatología-ensemble de los propios hindcasts) y documentarla.
- **λ en grid gruesa y sobre el solape 1-6.** Paso 0,1 y promediado sobre
  todo el solape: un λ que varía con el lead (λ alto en L1, bajo en L6)
  queda aplanado en un único valor por bioma. Es la simplicidad deliberada
  de CLIMATE-007; con hindcasts reales cabe estimar λ(lead) si el OOS lo
  sostiene.
- **Emparejamiento de miembros por índice** (`m mod M_markov`): los miembros
  BCSD y Markov no tienen correspondencia física; es una convención
  determinista para mezclar ensembles de distinto tamaño sin remuestreo.
  Alternativas (poolar ambos ensembles) cambiarían la dispersión del
  fusionado y, con ella, el CRPS y el gate.
- **Lead 0 sin componente estadístico.** ENS-001 empieza en el mes 1; el
  lead 0 va puro BCSD (o degradado si su CRPSS ≤ 0). Si el BCSD real no
  bate a la climatología ni en L0 para un bioma —contra lo que reporta
  Weber et al. en general, pero posible por bioma/celda—, el gate lo dirá.
- **BCSD solo hasta el lead 6.** El producto llega a ~7 meses; los leads
  7-24 son Markov×ENSO, es decir, proyección condicional por escenarios
  (doc 09), no predicción. Que el gate degrade muchos de esos leads a
  climatología es el comportamiento sano, no un fallo.
- **Sin corrección propia.** Si el acceso al WDCC se retrasa, la tentación
  será «corregir» un SEAS5 crudo descargado de otro sitio: no hacerlo sin
  validación independiente (ver «por qué no se reimplementa»).
- **Estacionalidad del gate.** El CRPSS se promedia sobre todos los meses
  de inicio; la barrera primaveral sugiere que el skill a igual lead
  depende del mes de emisión. Un gate por (bioma, lead, mes de inicio)
  necesitará muchos más hindcasts para no sobreajustar.
- **Umbrales de activación ilustrativos.** 100/50/200 mm/mes son órdenes de
  magnitud por bioma, no calibración: otro umbral mueve la frecuencia base,
  el CRPSS de activación y el punto donde el gate degrada. Con datos reales
  el umbral debe fijarse *a priori* (p. ej. cuantil climatológico) y
  documentarse junto a cada curva; cambiarlo tras ver el skill es
  sobreajuste del gate.
- **Climatología de activación del mismo pool.** La referencia se estima
  de las observaciones del hindcast evaluado (climatología hindcast
  estándar, con 24 casos es ruidosa: una frecuencia 0,5 tiene error ~0,1).
  Con el dataset real debe salir de un periodo de referencia disjunto de
  los casos OOS o con leave-one-out; si no, el CRPSS de activación es
  ligeramente optimista.
- **Activación mensual por celda ≠ ventana.** La definición elegida es
  superación del umbral en el mes del lead, por celda; no «≥1 mes húmedo en
  una ventana» ni agregación espacial a cuenca. Otra definición de
  activación daría otra curva y otro gate: cambiarla exige cambiarla en
  código, tests y esta sección a la vez.
- **Dos gates, dos degradaciones.** El gate de precipitación degrada el
  ensemble a la climatología continua; el de activación degrada la
  probabilidad a su climatología. Un lead puede pasar uno y no el otro
  (en la fixture, L12 en los tres biomas): emitir ambos productos con el
  mismo gate sería un error de diseño, no una simplificación.
