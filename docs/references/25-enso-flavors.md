# Sabores ENSO EP/CP e interacción con el Atlántico Niño (CLIMATE-020)

Módulo: `mal_data_climate/ml/enso_flavors.py` ·
Demo: `python -m mal_data_climate.ml.enso_flavors --demo` (sintética, etiquetada) ·
Validación real: `python -m mal_data_climate.ml.enso_flavors --real` (CPC + OISST + CHIRPS + ONI locales, sin red salvo `--refresh-cpc`)

> Re-ejecución con la SST observada ampliada a 2024 (mismos modelos y shrinkage): ver [28](28-sst-2024-reevaluacion.md). EP sigue con n=2: no hay estimación EP nueva y la conclusión no cambia.

## Base científica

Cai et al. (2025), *Nature Reviews Earth & Environmental Sciences* 6:503–520
(DOI 10.1038/s43017-025-00705-7):

- El Niño **EP** (Pacifico oriental) seca el Sahel **−0.73 mm/d** en el
  compuesto del paper, frente a **−0.12 mm/d** del **CP** (Pacifico central):
  el ONI agrupado mezcla dos sabores con impactos muy distintos.
- La **La Niña CP** llega más húmeda que la EP.
- **El Niño + Atlantic Niña** (ATL3 fría) amplifica el dipolo seco en la
  costa de Guinea / húmedo en el Sahel: la interacción ONI×ATL3 es el
  término que operacionaliza esa co-ocurrencia.

Este módulo estratifica el DJF previo al JJAS objetivo en EP/CP y evalúa si
esa estratificación —o las interacciones con ATL3/CANI— mejora el incumbente
ATL3+ONI agrupado en las bandas de latitud de Ghana. Los compuestos del
paper son de regiones (Sahel/costa guineana) que no coinciden píxel a píxel
con nuestras bandas <6°/6–8.5°/≥8.5°: el test es de transferencia, no de
reproducción del −0.73/−0.12.

## Sondas CPC: qué URL existe y cuál no (2026-12-15)

| URL probada | Resultado literal (sonda `curl -I`, 2026-12-15) |
|---|---|
| `https://www.cpc.ncep.noaa.gov/data/indices/nino12.ascii.txt` | `HTTP/1.1 404 Not Found` |
| `https://www.cpc.ncep.noaa.gov/data/indices/nino4.ascii.txt` | `HTTP/1.1 404 Not Found` |

Esas dos rutas **no existen** en ese formato. El fichero público equivalente
de CPC, verificado con sonda (`HTTP/1.1 200 OK`, `Content-Length: 67087`),
es el ERSSTv5 mensual con una fila por mes y las columnas VALOR/ANOM de
Niño1+2, Niño3, Niño4 y Niño3.4 (base 1991–2020). De ahí se leen las
**anomalías** de Niño1+2 (4.º token) y Niño4 (8.º token) —el parser de
`:func:`parse_ersst_nino_text` está testeado contra un intercambio de
columnas VALOR↔ANOM, que daría gradientes ≈ −28 °C en vez de ≈ ±1 °C—.

### Procedencia de la descarga

| Campo | Valor |
|---|---|
| Producto | NOAA CPC ERSSTv5 monthly Niño indices, anomalías vs 1991–2020 |
| URL de descarga | `https://www.cpc.ncep.noaa.gov/data/indices/ersst5.nino.mth.91-20.ascii` |
| Fichero local | `data/raw/enso/ersst5.nino.mth.91-20.ascii` (fuera de git: `data/**` ignorado) |
| Descarga | 2026-12-15T22:53:06Z, 67 087 bytes, 918 filas mensuales (1950-01…2026-06) + cabecera |
| sha256 | `bedcd0683c07f7ccb2ae358a90cb39d57413dcc8881027e0c30a1811f6d58012` |
| Re-descarga | `download_cpc_nino_series()` en el módulo (la usa `--real --refresh-cpc`) |

El ONI sigue siendo el de `data/raw/enso/oni.csv`
(`evaluation.real_data`, sha256 observado en la corrida:
`b792b7b2dc7b8b57cf08c0265de6a5de4b788d200197efb9b2816f7daf33d530`), y la SST
la de CLIMATE-018 (`data/raw/sst/oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc`).

## Clasificación EP/CP del DJF previo (criterio fijado, no ajustado)

Para el año objetivo `Y`, con DJF = dic(Y−1), ene(Y), feb(Y):

- `ONI_DJF` = ONI asignado a **enero** —la triada DJF en la convención de
  `evaluation.real_data` (mes central)—.
- `gradiente_DJF = media(Niño1+2_anom − Niño4_anom)` en dic–feb (°C).
- **El Niño** (`ONI_DJF ≥ +0.5`): **EP** si `gradiente > 0 °C`, **CP** si `≤ 0`.
- **La Niña simétrica** (`ONI_DJF ≤ −0.5`): **EP** si `gradiente < 0` (el este
  enfría más), **CP** si `≥ 0`; el estrato de evaluación es «La Niña» sin split.
- Resto: **neutral**, sin sabor.

El umbral 0 °C es el signo del dipolo zonal (qué cuenca domina); no es una
constante de Cai et al. ni está ajustado a la lluvia. Es sensible en el
borde: 2019 clasifica EP con gradiente **+0.01 °C**.

### Tabla de eventos (años utilizables 2000–2020)

Salida literal de `--real` (ONI_DJF / gradiente / Niño1+2 / Niño4 DJF):

| Año | ONI_DJF | Grad | Niño1+2 | Niño4 | Estrato | Sabor |
|---|---|---|---|---|---|---|
| 2000 | −1.47 | +0.71 | −0.67 | −1.39 | La Niña | CP |
| 2001 | −0.76 | +0.20 | −0.69 | −0.89 | La Niña | CP |
| 2002 | −0.15 | −0.95 | −0.62 | +0.33 | Neutral | — |
| 2003 | +0.90 | −0.33 | +0.37 | +0.70 | El Niño CP | CP |
| 2004 | +0.34 | −0.43 | −0.02 | +0.41 | Neutral | — |
| 2005 | +0.62 | −1.01 | −0.20 | +0.81 | El Niño CP | CP |
| 2006 | −0.86 | +0.12 | −0.36 | −0.48 | La Niña | CP |
| 2007 | +0.62 | −0.18 | +0.49 | +0.68 | El Niño CP | CP |
| 2008 | −1.76 | +0.74 | −0.64 | −1.38 | La Niña | CP |
| 2009 | −0.89 | +0.44 | −0.43 | −0.87 | La Niña | CP |
| 2010 | +1.47 | −0.73 | +0.33 | +1.06 | El Niño CP | CP |
| 2011 | −1.29 | +0.79 | −0.51 | −1.30 | La Niña | CP |
| 2012 | −0.71 | +0.81 | −0.17 | −0.98 | La Niña | CP |
| 2013 | −0.24 | −0.68 | −0.75 | −0.07 | Neutral | — |
| 2014 | −0.24 | −0.30 | −0.35 | −0.06 | Neutral | — |
| 2015 | +0.73 | −0.89 | −0.09 | +0.79 | El Niño CP | CP |
| 2016 | +2.50 | +0.50 | +1.77 | +1.27 | **El Niño EP** | EP |
| 2017 | −0.08 | +1.05 | +0.91 | −0.15 | Neutral | — |
| 2018 | −0.71 | −0.73 | −1.17 | −0.44 | La Niña | EP |
| 2019 | +0.99 | +0.01 | +0.80 | +0.79 | **El Niño EP** | EP |
| 2020 | +0.71 | −0.96 | −0.13 | +0.83 | El Niño CP | CP |

Conteo utilizable: **EP 2** (2016, 2019), CP 6, La Niña 8, neutral 5. En años
de test (2008–2020): EP 2, CP 3, La Niña 5, neutral 3. Que solo haya
dos EP en dos décadas es el hecho central de esta feature.

## Shrinkage: coeficientes por sabor con pooling parcial

Modelo `ep_cp_shrunk` (diseño base [ATL3_MJ, ONI_MJ], el del incumbente):
se ajusta el OLS agrupado `β_pooled` con el entrenamiento completo y, para
EP y CP por separado, un OLS de sabor `β_f` **solo si** hay `n_f ≥ 3` eventos
de ese sabor en entrenamiento. Cada β de sabor se encoge hacia el agrupado:

```
β_f_shrunk = w·β_f + (1−w)·β_pooled ,  w = n_f/(n_f + K),  K = 5 años
```

con `K=5` («5 pseudo-años de prior agrupado»: con 5 eventos, el sabor pesa
la mitad). El año de test usa su β encogido si es El Niño EP/CP con ajuste
de sabor disponible; La Niña, neutral y cualquier sabor sin datos usan el
agrupado. σ sale de los residuos de entrenamiento del propio modelo.

Consecuencia en esta muestra, declarada sin maquillar: el modelo de sabor
**nunca ajusta un coeficiente EP en test** (en el split de 2017 hay 1 EP en
entrenamiento; en el de 2020 hay 2; el mínimo es 3). Solo se aplica en los
años CP de test **2010, 2015 y 2020**. El estrato EP de test tiene n=2, así
que su CRPSS se declara **sin estimar** en las tres bandas (regla n<3).

## Protocolo walk-forward (y una diferencia con CLIMATE-018)

Mismo protocolo que CLIMATE-018 salvo el fin de la precipitación: expansivo
MJ→JJAS por bandas (coastal <6° / forest 6–8.5° / savanna ≥8.5°), `min_train=8`,
climatología SST recomputada por split solo con años < Y, CHIRPS vía
`evaluation.real_data.load_real_precip`, años con algún mes JJAS imputado
fuera del score. La diferencia: aquí precipitación **2000-01…2020-12**
(21 años utilizables, 13 de test 2008–2020) en vez de 2000-01…2018-03,
porque (i) el límite duro es la SST, que termina en 2020-12, y (ii) la
caché CHIRPS local verificada el 2026-12-15 está **completa** en el rango
(`missing_months=[]`, ningún mes imputado), mientras que en CLIMATE-018 los
huecos de entonces forzaron excluir 2014–2016 y truncar en 2018-03. La regla
de exclusión no cambia: en un entorno con la caché antigua, esos años
volverían a quedar fuera automáticamente. Por lo mismo, el CRPSS del
incumbente no es comparable con el de la ref. 16 (conjunto de test distinto:
13 años frente a 7); los Δ de abajo sí son internos a esta corrida.

Modelos: `atl3_oni` (incumbente, referencia), `atl3_oni_oni_x_atl3`
(+ ONI×ATL3), `atl3_oni_cani_oni_x_cani` (+ CANI + ONI×CANI, con CANI de
`eani_cani`) y `ep_cp_shrunk`.

## Resultados literales (`--real`, 2026-12-15)

### ΔCRPSS por banda y modelo (vs ATL3+ONI agrupado)

| Banda | CRPS clima | Incumbente CRPSS | Δ ONI×ATL3 | Δ ONI×CANI | Δ EP/CP encogido |
|---|---|---|---|---|---|
| coastal | 16.829 | +0.0229 | **+0.0421** (CRPSS +0.0650) | −0.4258 (−0.4029) | −0.1908 (−0.1679) |
| forest | 17.467 | +0.1704 | −0.1065 (+0.0639) | −0.6941 (−0.5237) | **+0.0399** (+0.2103) |
| savanna | 11.819 | −0.0111 | −0.0221 (−0.0332) | −0.3599 (−0.3709) | −1.0009 (−1.0120) |

### CRPSS por estrato DJF previo (n<3: sin estimar)

Estrato EP: **n=2 en las tres bandas → sin estimar** (ningún CRPSS EP se
afirma en este documento).

| Banda | Estrato | n | ATL3+ONI | +ONI×ATL3 | +ONI×CANI | EP/CP |
|---|---|---|---|---|---|---|
| coastal | El Niño CP | 3 | −0.4614 | −0.3652 | −0.3690 | −1.1726 |
| coastal | La Niña | 5 | +0.3703 | +0.3612 | −0.9474 | +0.3760 |
| coastal | Neutral | 3 | +0.0997 | +0.1068 | +0.0881 | +0.0986 |
| forest | El Niño CP | 3 | +0.3478 | +0.4207 | +0.1439 | +0.4667 |
| forest | La Niña | 5 | +0.3350 | −0.0076 | −1.4608 | +0.3434 |
| forest | Neutral | 3 | −0.0913 | −0.0851 | −0.1211 | −0.0938 |
| savanna | El Niño CP | 3 | +0.1370 | +0.0712 | +0.2304 | **−6.1274** |
| savanna | La Niña | 5 | −0.0445 | −0.0893 | −1.1397 | −0.0455 |
| savanna | Neutral | 3 | −0.0375 | −0.0239 | −0.0693 | −0.0644 |

El −6.1274 de savanna/CP tiene nombre y año: en el split de **2015** el OLS
de sabor CP, ajustado con 4 eventos CP (2003/05/07/10, cuyo ONI_MJ era
≤ −0.16), extrapola a ONI_MJ = +1.12 con coeficientes (−80, −274) encogidos
a (−30, −127): μ=13.4 mm frente a una observación de 183.7 (μ agrupada
172.9). No es un error de código —es la inestabilidad documentada abajo—,
pero invalida el modelo tal cual está especificado.

## Decisión de adopción

**No se adopta ningún modelo nuevo.** ONI×ATL3 solo mejora en coastal
(+0.0421) y degrada forest (−0.1065) y savanna (−0.0221); ONI×CANI degrada
las tres bandas (Δ −0.43/−0.69/−0.36, con La Niña estratificada entre
−0.95 y −1.46); EP/CP encogido solo mejora en forest (+0.0399) y se hunde en
savanna (Δ −1.0009) y coastal (−0.1908), y su estrato EP ni siquiera es
estimable (n=2 <3). Se mantiene el incumbente **ATL3+ONI agrupado** donde
bate a la climatología (coastal +0.0229, débil; forest +0.1704) y la
**climatología en savanna** (incumbente −0.0111 ≈ 0). Reabrir solo con serie
de precipitación/SST posterior a 2020 que acumule eventos EP de test, o con
una regularización del ajuste por sabor que impida la extrapolación fuera
del rango MJ del subconjunto (p. ej. ridge sobre las desviaciones de sabor)
pre-registrada antes de mirar el Δ.

La fixture sintética de `--demo` (pendiente ONI plantada EP −40 / CP −5)
da ΔCRPSS(ep_cp_shrunk) = **+0.1212**: demuestra que la maquinaria separa
sabores cuando la señal está construida, y nada más.

## Uso mínimo

```python
import numpy as np
from mal_data_climate.ml.enso_flavors import (
    classify_djf, compute_djf_classifications, evaluate_observed_flavor_walk_forward,
    load_ersst_nino, shrink_coefficients,
)

cpc = load_ersst_nino("data/raw/enso/ersst5.nino.mth.91-20.ascii")  # Niño1+2/Niño4 CPC
classify_djf(oni_djf=2.50, gradient_djf=0.50)          # ('el_nino_ep', 'EP') — DJF2016
shrink_coefficients(beta_pooled, beta_flavor, n_flavor=5)  # K=5: punto medio sabor/agrupado
por_banda = evaluate_observed_flavor_walk_forward(...)    # ATL3+ONI vs interacciones vs EP/CP
por_banda["forest"].delta_crpps_vs_reference
por_banda["forest"].crpss_by_stratum["el_nino_ep"]     # None: n=2 < 3, sin estimar
# o, completo y offline: python -m mal_data_climate.ml.enso_flavors --real
```

Verificación de esta feature (solo su ámbito):

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  uv run pytest tests/test_enso_flavors.py -q
uv run ruff check mal_data_climate/ml/enso_flavors.py tests/test_enso_flavors.py
uv run mypy --strict mal_data_climate/ml/enso_flavors.py
```

## Limitaciones

- **n diminuto de EP (2 eventos utilizables, 2 de test).** Es la limitación
  principal: el estrato EP no se estima (n<3) y el coeficiente EP jamás se
  aplica en test (`n_train_EP ≥ 3` nunca ocurre). Nada de lo anterior es un
  test de la magnitud −0.73 mm/d de Cai et al.: con dos eventos no hay
  compuesto posible en estas bandas/periodo.
- **Extrapolación del OLS por sabor.** El subconjunto CP tiene ONI_MJ en
  rango negativo (el El Niño de invierno se ha desvanecido en mayo–junio) y
  el test incluye valores de signo contrario; el encogimiento `n/(n+5)` no
  penaliza la colinealidad ni la extrapolación, y el split savanna-2015 lo
  pagó con μ=13.4 (ver resultados). Un ridge sobre desviaciones de sabor
  sería el arreglo natural, pero cambiarlo tras ver el Δ sería barrido de
  configuraciones: queda para una feature con el método pre-registrado.
- **No-estacionariedad (Zhang 2023).** La frecuencia de sabores y su
  teleconexión sobre África occidental no son estacionarias; coeficientes
  estimados con 2–6 eventos de un sabor en 2000–2020 no son trasladables a
  otro periodo sin reestimación. El walk-forward expansivo mitiga la fuga,
  no la deriva física.
- **Umbral de gradiente 0 °C y borde 2019 (+0.01).** Otro umbral (p. ej.
  |grad| > 0.2 °C con zona intermedia) reclasificaría 2019 y cambiaría el
  conteo EP. El 0 está fijado en `GRADIENT_THRESHOLD` y es configurable en
  `classify_djf`/`compute_djf_classifications`; no se ha barrido.
- **ONI_DJF = triada en enero.** Es la convención del repo (`align_enso`
  asigna DJF→enero); la media dic–feb del ONI mensual daría la misma
  clasificación en 2000–2020, pero no es la definición usada.
- **ERSSTv5 con base 1991–2020 (producto fijo).** Las anomalías CPC ya
  vienen referenciadas a todo el periodo, incluido el futuro respecto a
  cada split: el gradiente DJF es una etiqueta del invierno observado
  antes de MJ —no entra lluvia futura—, pero no es una climatología
  expansiva recomputada como la SST de `eani_cani`. Declarado, no oculto.
- **Sabor de invierno, predictores de primavera.** La clase se fija con el
  DJF, pero ATL3/CANI/ONI entran en MJ: un EP de invierno puede ser CP en
  MJ (y viceversa en rango). Es el diseño pedido (sabor del DJF previo);
  la interacción ONI×ATL3 en MJ no captura la etiqueta de invierno.
- **Pool parcial simple y simetría La Niña plegada.** La Niña y neutral
  siempre usan el coeficiente agrupado: si la La Niña CP/EP difieren (como
  sugiere Cai et al.), este modelo no lo recoge —solo se estratifica el
  CRPSS. Y el σ gaussiano homocedástico por split es el de todo el repo
  (CLIMATE-018): insuficiente como pronóstico operativo.
- **Bandas de latitud, no el Sahel del paper.** `savanna` (≥8.5°) es el
  análogo más cercano al Sahel de Cai et al. y es justamente donde el
  incumbente no bate a la climatología (−0.0111) y el modelo de sabor se
  rompe; no hay lectura «el paper se confirma en el Sahel» posible aquí.
