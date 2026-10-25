# Coherencia espacial en las trayectorias Monte Carlo

## El problema: muestrear celdas, no años

El pipeline genera trayectorias Monte Carlo del clima para alimentar el
modelo de hábitat de malaria. La decisión que parece inocente es remuestrear
cada celda de la rejilla por separado: para cada píxel se sortea un año
histórico y se construye un mapa. Suena razonable porque cada celda conserva
su distribución marginal, pero rompe dos propiedades que el sistema necesita.

### 1. Mapas incoherentes

ENSO no es un fenómeno local. El Niño desplaza la convección y la lluvia en
bloques regionales enteros: un año húmedo lo es en amplias zonas, no en un
píxel mientras el vecino vive un año seco. Si cada celda sortea su año de
forma independiente, el mapa resultante alterna años de El Niño y de La Niña
entre celdas contiguas. La marginal de cada celda es correcta; el mapa no
existe en ningún año real.

### 2. Incertidumbre regional subestimada

El segundo fallo es más grave porque no se ve en el mapa, se ve en el
intervalo. Separemos la precipitación de un año `t` en una celda `s`:

```
Y_t(s) = mu(s) + e_t + eps_t(s)
```

- `mu(s)` es la climatología espacial de la celda.
- `e_t` es la anomalía común del año (la señal ENSO): afecta a todas las
  celdas a la vez.
- `eps_t(s)` es la variación idiosincrática de esa celda, aproximadamente
  independiente entre celdas.

El agregado regional de un miembro es la media sobre las `n` celdas:

```
R_t = (1/n) * sum_s Y_t(s) = mu_bar + e_t + (1/n) * sum_s eps_t(s)
```

Con **años completos**, la varianza del agregado es:

```
Var(R_t) = Var(e_t) + Var(eps) / n
```

Con **celdas independientes**, cada celda sortea su propio año, así que las
`e_t` también se cancelan al promediar:

```
Var(R_t) = Var(eps) / n
```

Con `n = 12.491` celdas activas, el segundo término es despreciable: el
intervalo regional de un muestreo independiente colapsa alrededor de la media
climatológica. No es que el modelo sea conservador; es que declara una
certeza que no tiene. La anomalía ENSO es común a toda la región y no
desaparece por promediar más celdas.

## La decisión: años-analog completos

El muestreo Monte Carlo opera sobre **años**, no sobre celdas. Un miembro del
ensemble es el campo espacial entero de un año histórico:

```
ensemble[k] = year_fields[año_analog_k]     # (12, lat, lon) o (n_celdas,)
```

Todos los píxeles de un miembro comparten el mismo año. Eso conserva
automáticamente la correlación espacial de ENSO y la estructura de los mapas:
cada miembro es un año que existió, no una combinación imposible de años.

### Selección de años-analog

`select_analog_years` ordena los años históricos por parecido con el año
objetivo. La firma de un año es su ONI medio anual y su fase:

| Fase | Regla |
|------|-------|
| El Niño | ONI > 0.5 |
| La Niña | ONI < -0.5 |
| Neutro | -0.5 <= ONI <= 0.5 |

La puntuación de un año candidato es:

```
score(año) = penalización_por_fase_distinta + |ONI(año) - ONI(objetivo)|
```

La penalización por fase (10.0) domina cualquier diferencia de ONI razonable:
primero se agrupa por fase y después se ordena por cercanía dentro de la fase.
Sin `target_year` no hay fase a la que condicionar y se toman años repartidos
por todo el registro, que es el caso climatológico.

### Del año-analog al miembro

`sample_analog_ensemble` elige `n_analog_years` años con
`select_analog_years` y sortea `n_members` posiciones entre ellos. Si hay más
miembros que años-analog se muestrea con reemplazo; si no, sin reemplazo. En
ningún caso se sortea una celda: el índice que se sortea es el del año, y la
copia que se devuelve es el campo entero.

## Uso

```python
import numpy as np
import pandas as pd
import xarray as xr

from mal_data_climate.data.analog import (
    get_ensemble_stats,
    sample_analog_ensemble,
    select_analog_years,
)

# CHIRPS mensual: (tiempo, lat, lon) -> (año, 12, lat, lon)
ds = xr.open_dataset("data/raw/chirps/ghana_chirps_monthly_1981_2024.nc")
years = list(range(1981, 2025))
year_fields = ds["precip"].values.reshape(len(years), 12, ds.sizes["lat"], ds.sizes["lon"])

# ONI: media anual por año
oni = pd.read_csv("data/raw/enso/oni.csv")
ensos = oni.groupby("year")["oni"].mean().to_dict()

# Años-analog de un objetivo El Niño y ensemble de 500 miembros
analogs = select_analog_years(20, target_year=2023, years=years, ensos=ensos)
ensemble = sample_analog_ensemble(
    500,
    year_fields,
    years=years,
    ensos=ensos,
    target_year=2023,
    n_analog_years=20,
    seed=0,
)

# Estadísticos por celda y para el agregado regional
stats = get_ensemble_stats(ensemble, region_mask=mascara_ghana)
```

`compute_quantiles` devuelve los cuantiles por celda con el eje de miembros
consumido. `regional_quantiles` promedia primero las celdas de la máscara y
después calcula los cuantiles entre miembros: el orden importa. Calcular
cuantiles por celda y promediarlos después no es lo mismo que cuantilizar el
agregado, y es otra forma de subestimar el intervalo regional.

## Evidencia con datos reales

CHIRPS mensual de Ghana, 1981-2024 (528 meses, 44 años, rejilla 140 x 100).
Objetivo 2023 (ONI medio 0.814, El Niño), 20 años-analog, 1.000 miembros y
máscara de 12.491 celdas con precipitación. El agregado es la precipitación
anual regional (mm/año):

| Muestreo | P10 | P50 | P90 | Ancho P10-P90 |
|----------|-----|-----|-----|----------------|
| Años-analog completos | 1.020,9 | 1.148,6 | 1.295,1 | **274,1** |
| Celdas independientes | 1.176,4 | 1.178,3 | 1.180,1 | **3,7** |

El intervalo por años-analog es **73,7 veces** más ancho. El de celdas
independientes se hunde alrededor de la climatología, exactamente como predice
`Var(eps)/n`.

La correlación media entre celdas contiguas a lo largo de los miembros es
**0,986** con años completos y **-0,000** con muestreo independiente: el
primero conserva la estructura espacial de ENSO; el segundo la destruye.

Los tests sintéticos de `tests/test_analog.py` reproducen los tres criterios
sin red: cada miembro coincide exactamente con un año del histórico, la
correlación entre vecinos supera 0,8 frente a ~0 del muestreo independiente, y
el ancho regional por años-analog es más de 10 veces el individual.

## Trade-offs y límites

- **No inventa años nuevos.** El ensemble es un remuestreo del registro
  histórico. No extrapola tendencias que no estén representadas en esos 44
  años; si el clima futuro sale del rango histórico, los años-analog no lo
  cubren.
- **Depende de una serie ENSO fiable.** Si faltan años de ONI, esos años no
  pueden condicionarse por fase y se omiten del ranking.
- **Con reemplazo hay miembros repetidos.** Es lo correcto para una
  distribución Monte Carlo; si se necesitan trayectorias únicas, hay que
  limitar `n_members` al número de años-analog.
- **La máscara regional define la pregunta.** El agregado es la media de las
  celdas de la máscara; una máscara que incluya celdas sin dato diluye la
  señal. En la evidencia se usan solo celdas con precipitación.

## Cómo falla esta arquitectura

- Sortear el año dentro del bucle de celdas «para que cada píxel tenga su
  año»: vuelve al problema original y el test de correlación espacial lo
  detecta.
- Cuantilizar por celda y promediar cuantiles después: el P10-P90 regional
  sale más estrecho que cuantilizando el agregado.
- Elegir años por su precipitación media sin mirar la fase ENSO: se pierde la
  condición que hace que un año sea análogo y no solo parecido en la media.
