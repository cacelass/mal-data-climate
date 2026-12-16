# Atlantic Niño dividido CAN/EAN + barrera primaveral ENSO (CLIMATE-014)

Módulo: `mal_data_climate/ml/eani_cani.py` ·
Demo: `python -m mal_data_climate.ml.eani_cani --demo` (sintética, etiquetada) ·
Validación real: `python -m mal_data_climate.ml.eani_cani --real` (OISST + CHIRPS + ONI locales, sin red)

> Re-ejecución con la SST observada ampliada a 2024 (mismos gates y umbrales): ver [28](28-sst-2024-reevaluacion.md). La conclusión de este documento no cambia.

## Base científica

Xing et al. (2024), *npj Climate and Atmospheric Science* 7:214
(DOI 10.1038/s41612-024-00762-7), sobre Zhang et al. (2023), *Science
Advances* 9:eadi5507:

- El Atlantic Niño se divide en un tipo **central (CAN)** —calentamiento
  centrado en ~20°W–15°W— y uno **oriental (EAN)** —calentamiento en la
  cuenca oriental y a lo largo de la costa de África occidental / Golfo
  de Guinea—.
- El EAN explica **>40 % de la varianza** de la lluvia JJA en zonas
  costeras del Golfo de Guinea; la contribución del CAN allí es
  despreciable (en Sudamérica el patrón se invierte: manda el CAN).
- En hindcast de la lluvia de África occidental, **EANI+Niño3.4 (r = 0.61)**
  supera a **ATL3+Niño3.4 (0.51)** y a CANI+Niño3.4 (~0.06 en correlación
  simple). Un único índice ATL3 mezcla los dos tipos y diluye la señal
  útil para la costa guineana — el problema que este módulo operacionaliza.

## Cajas: qué es del paper y qué es decisión nuestra (leer antes de citar)

Verificado en el HTML del editor: Zhang/Xing definen CANI/EANI **por EOF,
no por cajas**:

```
EANI = (PC1 + PC3)/√2 ,   CANI = (PC1 − PC3)/√2
```

sobre anomalías SST del Atlántico tropical (40°W–20°E, 10°S–10°N en
Xing et al.), con PC1/PC3 normalizadas por su desviación típica.
:func:`eani_cani_from_pcs` implementa exactamente ese combinador para
PCs ya calculadas; desde la ronda 2, :func:`estimate_atlantic_nino_eofs`
estima además la EOF desde SST (ver § Validación real).

El índice operativo desde campos SST es un **proxy de caja** transparente:

| Índice | Caja (lon × lat) | Estado |
|---|---|---|
| ATL3 | [−20°, 0°] × [−3°, 3°] | **Publicada**: media SSTA 20°W–0°, 3°S–3°N (Zebiak 1993, citada por Xing et al.) |
| CAN (proxy) | [−25°, −10°] × [−3°, 3°] | Decisión documentada: centrada en −17.5°, dentro del «~20°W–15°W» descrito; ensanchada ±7.5° para muestrear el patrón |
| EAN (proxy) | [−10°, +10°] × [−3°, 3°] | Decisión documentada: cuenca oriental hasta la costa del Golfo de Guinea (10°E), misma banda que ATL3 |

Consecuencia honesta: **el proxy de caja no es el índice PC del paper**.
Su correlación con él se validó en la ronda 2 sobre SST real
(§ Validación real: mensual +0.779 EANI / +0.821 CANI): correlacionan
bien, pero no son intercambiables.
Los bordes son inclusivos (el meridiano −10° cuenta para CAN y EAN si la
retícula lo contiene) y la media es ponderada por cos(lat) ignorando NaN
(celdas de tierra en la caja EAN). Las anomalías se calculan contra la
climatología de cada mes calendario en un **periodo base común**
(`baseline_years`) para las tres cajas, y las series salen en °C sin
estandarizar por caja: estandarizar ocultaría que CAN y EAN tienen
amplitudes distintas. Si un mes presente en la serie no existe en el
periodo base, la función lanza error en vez de rellenar en silencio.

## Matriz de transición estacional con barrera primaveral

Extensión de ENS-001 (`enso_scenarios.py`): la probabilidad
P(fase_{t+1} | fase_t) ya no es una única matriz todo-el-año:

- :func:`estimate_monthly_transition_matrices` estima 12 matrices
  (12, 3, 3) indexadas por el **mes de origen** (el mes en t). Solo
  cuentan pares consecutivos (t, t+1) — nunca se concatenan estaciones
  no consecutivas para «completar» un mes escaso.
- :func:`estimate_barrier_transition_matrices` agrupa en dos regímenes:
  orígenes en **MAM (marzo–mayo**, `SPRING_BARRIER_MONTHS`) —«barrera»,
  las transiciones que salen de la primavera boreal— frente al resto del
  año. La convención es por mes de origen: cruzar la barrera primaveral
  es salir de MAM hacia MJJAS.
- Cada régimen/mes lleva su propio suavizado Dirichlet
  (`P_ij = (C_ij + alpha) / (Σ_j C_ij + 3·alpha)`; un régimen sin
  observaciones en una fila queda uniforme, no indefinido) y cada matriz
  se valida como estocástica (filas ≥ 0 que suman 1) con
  `validate_transition_matrix(s)` de ENS-001.

Las fases de entrada son códigos 0/1/2 (La Niña/Neutral/El Niño) de
`classify_enso_phases` (umbrales ONI ±0.5) o cualquier clasificador
equivalente. Como en ENS-001, propagar estas matrices a >12 meses sigue
siendo **proyección condicional por escenarios**, no predicción: la
matriz mensual solo hace la pérdida de persistencia en primavera
explícita en vez de promediarla todo el año.

## Walk-forward sintético (ronda 1): ΔCRPSS literal — solo maquinaria

La fixture de esta sección queda como **test de maquinaria etiquetado**:
prueba que el código discrimina EANI de ATL3 cuando la señal está
plantada, y nada más. La validación de skill está en la sección
siguiente, con datos reales.

Fixture etiquetada (`make_synthetic_atlantic_fixture`, 40 años, semilla
42): latentes anuales EAN/CAN/Niño3.4 independientes; la SST de la caja
EAN lleva el latente EAN (peso estacional máximo en MJ), la del CAN el
latente CAN; la lluvia JJAS sur/costa construida responde
`160 + 20·EAN + 8·Niño3.4 + ruido(22)` (el EAN explica ≈42 % de la
varianza construida, en línea con el >40 % costero del paper); ATL3, al
mezclar ambas cajas, diluye la señal — el fenómeno de Xing et al.
plantado a propósito.

Evaluación expansiva (25 años de test tras 15 mínimos): en cada split la
climatología SST se estima solo con años < Y; predictores = medias MJ
(mayo–junio) de EANI/ATL3 y Niño3.4 (plazo MJ→JJAS, como en el esquema
de predictores del paper); OLS gaussiano por modelo; climatología =
N(media, desv.) de entrenamiento; CRPS gaussiano cerrado de
`mal_data_climate/evaluation/hindcast.py` (misma maquinaria del repo).

Salida literal de la demo (redondeo de impresión; `ΔCRPSS` exacto = diferencia de CRPSS):

```
Correlacion MJ vs lluvia JJAS sintetica: EANI +0.597  ATL3 +0.557  CANI +0.133
Walk-forward JJAS sur/costa sintetica (25 anios de test, MJ -> JJAS):
  CRPS medio  [EANI+Nino3.4] 14.968   [ATL3+Nino3.4] 15.667   climatologia 18.549
  CRPSS vs climatologia: EANI+Nino3.4 +0.1931   ATL3+Nino3.4 +0.1554
  DeltaCRPSS literal: +0.0377
```

**ΔCRPSS = +0.0377** en esta fixture: supera el umbral +0.02 del backlog
*porque la señal EAN está plantada en la construcción*. Esto demuestra
que la maquinaria (cajas → anomalías → regresión walk-forward → CRPS)
discrimina EANI de ATL3 cuando la física del paper está en los datos;
**no demuestra skill en datos reales**. Con datos reales el resultado
puede no alcanzar +0.02 y habrá que reportarlo tal cual.

## Validación real (ronda 2, vía A): SST observada, EOF y JJAS por bandas

### Procedencia de la SST

Descarga única el 2026-12-15 vía el servicio NCSS (subset) de NOAA PSL
sobre OISST v2.1 highres mensual —no se descargó el fichero global de
2.25 GB—, guardada fuera de git en `data/raw/sst/` (con sidecar
`oisst_provenance.json`):

| Campo | Valor |
|---|---|
| Producto | NOAA OISST v2.1 (1/4°), media mensual `sst.mon.mean.nc` (PSL THREDDS) |
| URL de descarga | `https://psl.noaa.gov/thredds/ncss/grid/Datasets/noaa.oisst.v2.highres/sst.mon.mean.nc?var=sst&north=10&west=-40&east=20&south=-10&horizStride=1&time_start=1982-01-01T00:00:00Z&time_end=2020-12-01T00:00:00Z&accept=netcdf` |
| Página del dataset | `https://psl.noaa.gov/data/gridded/data.noaa.oisst.v2.highres.html` |
| Fichero local | `data/raw/sst/oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc` |
| Tamaño / sha256 | 36 551 380 bytes / `ae7ef92998fd37cca32570e94685ca7c99f5d019ed200fab9ef5e74d483848a3` |
| Cobertura | 468 meses (1982-01…2020-12) × 81 lat (−9.875…10.125, caja nominal 10°S–10°N) × 241 lon (320°E…380°E = 40°W–20°E), `horizStride=1` |
| Lectura | `:func:`load_oistt_monthly`` (xarray; tierra/fuera de [−5, 50] °C → NaN) |

La caja pedida (−40…20 / −10…10) contiene la sugerida (−30…15 / −8…8) y
es la región de la EOF del paper, necesaria para estimarla.

### EOF del paper vs proxy de caja

:func:`estimate_atlantic_nino_eofs` estima EOF1/EOF3 por SVD sobre las
anomalías de la región Atlántico Niño, ponderando por cos(lat) y usando
solo celdas finitas en todos los meses (**14 109 celdas** de océano).
Climatología mensual de referencia: **1991–2020** (periodo base
documentado de esta validación); periodo de análisis común:
**1982-01…2018-12 (444 meses)**. PCs normalizadas por su desviación y
orientadas sin tocar la lluvia: PC1 con correlación positiva frente a la
media de cuenca, patrón PC3 frente al dipolo EAN−CAN de las cajas
(de ahí el signo, y solo el signo). Varianza explicada: **PC1 = 0.4872,
PC3 = 0.0719**.

Correlación proxy de caja vs índice EOF `(PC1∓PC3)/√2` (mismo periodo
base y de análisis en ambas series):

| Par | Mensual (n = 444) | Media MJ (n = 37 años) |
|---|---|---|
| EANI proxy vs EANI-EOF | **+0.7792** | **+0.7737** |
| CANI proxy vs CANI-EOF | **+0.8211** | **+0.8739** |

Lectura: los proxies de caja reproducen razonablemente los índices EOF
del paper en este SST/periodo (r ≈ 0.78–0.87), sin ser idénticos. Es la
validación que pedía el reviewer para poder usar las cajas como
predictores cuando no hay EOF operativa; no convierte el proxy en el
índice publicado.

### Walk-forward observado JJAS por banda (MJ → JJAS)

Datos, sin duplicar VAL-003: precipitación de la caché CHIRPS vía
`evaluation.real_data.load_real_precip` (2000-01…2018-03, bandas de
latitud coastal < 6° / forest 6–8.5° / savanna ≥ 8.5°), ONI real de
`data/raw/enso/oni.csv` alineado con `align_enso` (mes central de cada
triada CPC; actúa como índice Niño3.4) e índices SST reales.
:func:`evaluate_observed_walk_forward` recomputa en cada split la
climatología SST solo con años < Y (expansiva), evalúa con OLS
gaussiano (misma maquinaria `crps_gaussian` de `evaluation.hindcast`)
y **excluye los años con algún mes JJAS imputado** (LOCF de la caché):
2014, 2015 y 2016 quedan fuera en las tres bandas. Quedan 15 años
JJAS (2000–2013, 2017), `min_train_years = 8` → **7 años de test**
(2008–2013, 2017). Modelos: `atl3_nino34` (referencia), `eani_nino34`,
`cani_nino34` y `eani_cani_nino34` (CANI entra en dos modelos).
Salida literal de `--real` (CRPSS vs climatología de entrenamiento):

| Banda | CRPS clim. | ΔCRPSS EANI+Niño3.4 vs ATL3 | Δ CANI+Niño3.4 | Δ EANI+CANI+Niño3.4 (vs ATL3 / vs EANI) |
|---|---|---|---|---|
| coastal | 18.210 | **−0.2536** (CRPSS: ATL3 +0.3102, EANI +0.0566) | +0.0203 (CANI +0.3305) | −0.2466 / +0.0070 (conjunto +0.0636) |
| forest | 19.460 | **−0.1887** (ATL3 +0.2181, EANI +0.0294) | +0.0784 (CANI +0.2965) | −0.4289 / −0.2402 (conjunto −0.2108) |
| savanna (norte) | 15.396 | +0.0209 (ATL3 −0.0206, EANI +0.0003) | −0.0635 (CANI −0.0841) | −0.3490 / −0.3699 (conjunto −0.3696) |

**Conclusión literal: con estos datos el ΔCRPSS de EANI frente a ATL3
es fuertemente negativo en coastal y forest, y ≈ 0 en savanna (donde
ATL3 tampoco bate a la climatología). El resultado del paper no se
transfiere a estas bandas de latitud ni a este periodo con proxies de
caja, predictores MJ y objetivo JJAS; CANI rinde mejor que ATL3 en el
sur (+0.02/+0.08) pero peor en el norte, y el modelo conjunto es
inestable.** No hay «sin degradar el norte» que afirmar: en savanna
ningún modelo con predictores atlánticos bate de forma útil a la
climatología en esta muestra. La fixture sintética de la sección
anterior (+0.0377) era circular y queda solo como maquinaria.

La reproducción completa (correlaciones + tabla) es un solo comando
offline: `uv run python -m mal_data_climate.ml.eani_cani --real`.

## Uso mínimo

```python
import numpy as np
from mal_data_climate.ml.eani_cani import (
    compute_atlantic_nino_indices,   # SST (t,lat,lon) -> EANI/CANI/ATL3
    estimate_barrier_transition_matrices,
    evaluate_walk_forward,
)
from mal_data_climate.ml.enso_scenarios import classify_enso_phases

idx = compute_atlantic_nino_indices(sst, lats, lons, months, years, (1991, 2020))
idx.eani, idx.cani, idx.atl3  # series mensuales en °C, mismo periodo base

phases = classify_enso_phases(oni)             # códigos ENS-001 0/1/2
mats = estimate_barrier_transition_matrices(phases, months)  # MAM vs resto

result = evaluate_walk_forward(years, lluvia_jjas, eani_mj, atl3_mj, nino34_mj)
result.delta_crpps  # CRPSS(EANI+Niño3.4) − CRPSS(ATL3+Niño3.4)

# Validación real (ronda 2): EOF desde SST + walk-forward observado por banda
from mal_data_climate.ml.eani_cani import (
    estimate_atlantic_nino_eofs, evaluate_observed_walk_forward, load_oistt_monthly,
)
sst_real = load_oistt_monthly("data/raw/sst/oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc")
eofs = estimate_atlantic_nino_eofs(anom_1991_2020_1982_2018, sst_real.latitudes, sst_real.longitudes)
eofs.eani_eof, eofs.cani_eof  # índices PC del paper (mensuales, periodo de análisis)
por_banda = evaluate_observed_walk_forward(...)  # ATL3/EANI/CANI/EANI+CANI + ONI, Δ vs ATL3
# o, completo y offline: python -m mal_data_climate.ml.eani_cani --real
```

Verificación de esta feature (solo su ámbito, determinista):

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  uv run pytest tests/test_eani_cani.py -q
uv run ruff check mal_data_climate/ml/eani_cani.py tests/test_eani_cani.py
uv run mypy --strict mal_data_climate/ml/eani_cani.py
```

## Limitaciones

- **Proxy de caja ≠ índice EOF del paper (validado, no intercambiable).**
  CANI/EANI publicados son combinaciones de PCs de una EOF del Atlántico
  tropical con dominio, periodo base y convención de signo concretos.
  Las cajas CAN/EAN de aquí son decisiones documentadas a partir de los
  centros descritos en el texto; en SST real correlacionan con los
  índices EOF a r = +0.78/+0.82 mensuales (+0.77/+0.87 en medias MJ,
  § Validación real), suficiente para usarlas como predictores
  declarados, no para citarlas como el índice de Zhang/Xing. La EOF de
  la ronda 2 usa todos los meses del año (no solo JJAS) y orienta PC3
  con la plantilla EAN−CAN de las propias cajas: el signo es
  convención, la correlación de series no.
- **Muestra anual pequeña y colinealidad (walk-forward real).** 15 años
  JJAS utilizables y 7 de test por banda; los predictores MJ EANI/CANI
  correlacionan ~0.75 entre sí, así que el modelo conjunto
  EANI+CANI+Niño3.4 es inestable (forest/savanna muy por debajo de la
  climatología). Los Δ por banda son estimaciones ruidosas: el signo
  negativo de EANI en el sur es el resultado observado, no una medida
  de alta precisión, y tampoco autoriza a barrer `min_train_years` o
  plazos hasta encontrar un signo favorable.
- **ONI como Niño3.4.** El paper usa el índice Niño3.4; aquí el
  predictor ENSO real es el ONI de CPC (misma región, triadas
  trimestrales asignadas al mes central). Es el estándar disponible en
  el repo (VAL-003), pero no es idéntico al Niño3.4 mensual del paper.
- **Bordes inclusivos:** un punto de retícula exactamente en −10° entra
  en CAN y en EAN a la vez. Con retículas de 1°–2.5° el efecto es de una
  columna; no es una partición disjunta tipo ATL3 = CAN ⊎ EAN.
- **Tres fases y Markov de orden 1 por mes.** Se pierde la amplitud del
  evento ENSO y la memoria más allá del mes anterior; las matrices
  mensuales (12 × 9 celdas) con series cortas quedan dominadas por el
  pseudoconteo Dirichlet — documentar `alpha` al reportar.
- **Convención de barrera por mes de origen MAM.** Otra convención
  legítima (por mes de destino, o ventana MAMJJ extendida a junio–
  julio) daría matrices de barrera distintas; la elegida está fijada en
  `SPRING_BARRIER_MONTHS` y es configurable vía `barrier_months`.
- **OLS gaussiano homocedástico.** Un solo σ de residuos de
  entrenamiento por modelo; sin inflación por incertidumbre de
  parámetros ni heterocedasticidad por régimen. Suficiente para comparar
  predictores; insuficiente como pronóstico probabilístico operativo.
- **Plazo MJ→JJAS elegido, no optimizado.** Replica el esquema de
  predictores de Xing et al. (MJ → JA); el backlog pide JJAS y el
  solape es parcial. En datos reales hay que barrer plazos (MJJ, AMJ…)
  antes de fijar el operativo.
- **Fixture construida con la señal (ronda 1, solo maquinaria).**
  ΔCRPSS +0.0377 y las correlaciones 0.597/0.557/0.133 están plantados
  por construcción (de ahí su parecido con 0.61/0.51/~0 del paper); la
  serie ENSO sintética tampoco lleva física de barrera plantada (su
  persistencia MAM vs. resto difiere por ruido muestral). La validación
  honesta con SST y lluvia observados está en § Validación real — y su
  ΔCRPSS de EANI es negativo en el sur: el +0.0377 de la fixture no
  debe citarse como skill.
- **Sin teledetección de gradiente:** el proxy EAN–CAN (dipolo zonal)
  sería un predictor adicional natural; no implementado aquí.
