# 24 — Gradiente atlántico invernal y lluvia JJAS (CLIMATE-019)

Experimento E1 del brief del researcher, sobre Bello & Li (2025),
*Environmental Research Letters* (DOI 10.1088/1748-9326/ae01c0): el
gradiente SST interhemisférico invernal (DJF) persiste hasta JAS,
intensifica la excursión del monzón de África occidental (SHL) y en el
paper se correlaciona con la lluvia del Sahel en JAS (r = 0.65). Aquí se
prueba si ese gradiente, tal como puede construirse con la SST local,
aporta skill incremental sobre el incumbente ATL3+ONI para predecir la
lluvia JJAS mensual de Ghana por bandas. Código:
`mal_data_climate/ml/atlantic_gradient.py`. Tests:
`tests/test_atlantic_gradient.py` (offline; con datos locales, 15 verdes).

> Re-ejecución con la SST observada ampliada a 2024 (mismos modelos y gate): ver [28](28-sst-2024-reevaluacion.md). Ningún candidato se adopta tampoco con la ventana ampliada.

## Etiqueta obligada del índice

El gradiente calculado aquí es un **proxy truncado (no AMM/SSTID
canónico; la caja corta la TNA a 5-10N)**, porque la SST disponible es el
subset OISST `40W-20E/10S-10N`. No es el índice AMM/SSTID de la
literatura: la caja local no contiene la TNA canónica completa (solo su
franja 5-10N) ni la TSA completa. Toda cita de estos resultados debe
llevar esa etiqueta.

- G_DJF, G_MAM = z(SST 5-10N, 40-15W) − z(SST 10S-5S, 40-15W), con la
  estacionalidad DJF (dic(Y−1)+ene(Y)+feb(Y)) o MAM (mar–may de Y).
- ATL3 = caja publicada 20W-0°, 3S-3N (`eani_cani.ATL3_BOX`, CLIMATE-014).
- ONI mensual de `data/raw/enso/oni.csv` alineado con
  `evaluation.real_data.align_enso` (mes central de cada triada CPC);
  ONI+ = max(ONI_MJ, 0), ONI− = min(ONI_MJ, 0) e interacción ONI×ATL3
  sobre las medias MJ (may–jun).

## Datos y rango real evaluado

| Fuente | Fichero local | Cobertura usada |
|---|---|---|
| SST OISST v2.1 mensual | `data/raw/sst/oisst_v21_monthly_atlantic_40W20E_10S10N_1982-2020.nc` (468 meses, rejilla 81×241; sha256 `ae7ef929…848a3` del sidecar `oisst_provenance.json`) | 1982-2020 |
| Precipitación CHIRPS mensual | caché `.npy` de `evaluation.real_data` (VAL-003/DATA-011), completa 1981-2024; **sin meses ausentes en 1982-2020** (`meses ausentes=[]`) | 1982-2020, agregada por bandas coastal/forest/savanna |
| ONI CPC | `data/raw/enso/oni.csv` | alineado mes a mes con la SST |

Rango del experimento: predictores con estación completa desde **1983**
(DJF(1982) carece de dic-1981 y se omite); años de test **2001-2020**
(la SST acaba en 2020 aunque CHIRPS llegue a 2024), **n_test = 20 años
por banda** (un valor JJAS anual por año: 20 observaciones, no 80 meses
independientes). El primer test (2001) entrena con 18 años (1983-2000),
por encima del mínimo pre-registrado de 12.

## Método (sin fuga)

Walk-forward expansivo `train < Y`, `min_train_years = 12` (rechaza menos
en código), MJ → JJAS por banda:

1. Para cada split Y, las anomalías de cada caja se calculan contra la
   climatología mensual de la **serie de caja** estimada solo con años
   `< Y` (`expanding_anomalies`). Con la máscara de tierra estática del
   OISST, esto equivale a promediar la anomalía por celda; la
   climatología del predictor nunca usa datos `>= Y`.
2. Las z del gradiente usan media/desviación solo de años `< Y`
   (`gradient_series`); el año Y se estandariza con estadísticas ajenas.
   Sus meses DJF/MAM/MJ son el predictor legítimo (anteriores a JJAS).
3. Regresión gaussiana: OLS con intercepto por modelo y banda, sigma =
   desviación de residuos de train (maquinaria de `evaluation.hindcast`:
   CRPS gaussiano en forma cerrada, CRPSS contra climatología
   gaussiana N(media, desv.) del objetivo JJAS de train).
4. Misma muestra para los cinco modelos (años con los cuatro predictores
   y JJAS completo no imputado); ΔCRPSS contra el incumbente.

Modelos pre-registrados —ni uno más, sin barrido para buscar el signo—:

| Modelo | Covariables |
|---|---|
| `atl3_oni` (incumbente) | ATL3(MJ), ONI(MJ) |
| `atl3_oni_g_djf` | + G_DJF |
| `atl3_oni_g_mam` | + G_MAM |
| `atl3_oni_posneg` | ATL3(MJ), ONI+(MJ), ONI−(MJ) |
| `atl3_oni_interaction` | ATL3(MJ), ONI(MJ), ONI(MJ)×ATL3(MJ) |

Reproducir: `uv run python -m mal_data_climate.ml.atlantic_gradient --real`.
La `--demo` sintética etiquetada existe solo como respaldo si `--real` no
puede correr por falta de datos locales (lo dice al invocarla); no es
evidencia.

## Resultados tal cual (ΔCRPSS vs incumbente; negativos incluidos)

| Banda | Modelo | CRPSS | ΔCRPSS | CRPS medio | CRPS clim. |
|---|---|---|---|---|---|
| coastal | `atl3_oni` | +0.0598 | +0.0000 | 16.341 | 17.380 |
| coastal | `atl3_oni_g_djf` | +0.0353 | **−0.0245** | 16.766 | 17.380 |
| coastal | `atl3_oni_g_mam` | +0.0577 | −0.0021 | 16.377 | 17.380 |
| coastal | `atl3_oni_posneg` | +0.0410 | −0.0188 | 16.667 | 17.380 |
| coastal | `atl3_oni_interaction` | +0.1083 | **+0.0485** | 15.497 | 17.380 |
| forest | `atl3_oni` | +0.1216 | +0.0000 | 15.167 | 17.266 |
| forest | `atl3_oni_g_djf` | +0.1521 | **+0.0306** | 14.639 | 17.266 |
| forest | `atl3_oni_g_mam` | +0.0646 | **−0.0570** | 16.150 | 17.266 |
| forest | `atl3_oni_posneg` | +0.1433 | +0.0217 | 14.791 | 17.266 |
| forest | `atl3_oni_interaction` | +0.0959 | −0.0257 | 15.611 | 17.266 |
| savanna | `atl3_oni` | +0.0409 | +0.0000 | 10.308 | 10.748 |
| savanna | `atl3_oni_g_djf` | +0.1112 | +0.0703 | 9.552 | 10.748 |
| savanna | `atl3_oni_g_mam` | +0.1105 | +0.0696 | 9.560 | 10.748 |
| savanna | `atl3_oni_posneg` | +0.0146 | −0.0263 | 10.591 | 10.748 |
| savanna | `atl3_oni_interaction` | +0.0216 | −0.0193 | 10.515 | 10.748 |

En matriz Δ (filas = modelo, columnas = banda):

| ΔCRPSS vs `atl3_oni` | coastal | forest | savanna |
|---|---|---|---|
| `atl3_oni_g_djf` | −0.0245 | +0.0306 | +0.0703 |
| `atl3_oni_g_mam` | −0.0021 | −0.0570 | +0.0696 |
| `atl3_oni_posneg` | −0.0188 | +0.0217 | −0.0263 |
| `atl3_oni_interaction` | +0.0485 | −0.0257 | −0.0193 |

## Gate pre-registrado y decisión

Regla en código (`gate_verdict_for_model`): adoptar un predictor nuevo
solo si **ΔCRPSS ≥ +0.02 en coastal Y forest** y **savanna no degrada
(Δ ≥ −0.02)**. Veredictos escritos por el propio programa al correr `--real`:

- `atl3_oni_g_djf`: coastal −0.0245 < +0.02; forest +0.0306 ≥ +0.02;
  savanna +0.0703 ≥ −0.02 → **NO adoptado** (falla coastal pese a mejorar
  en forest y savanna).
- `atl3_oni_g_mam`: coastal −0.0021 < +0.02; forest −0.0570 < +0.02;
  savanna +0.0696 → **NO adoptado**.
- `atl3_oni_posneg`: coastal −0.0188 < +0.02; forest +0.0217 ≥ +0.02;
  savanna −0.0263 < −0.02 (degrada: veta) → **NO adoptado**.
- `atl3_oni_interaction`: coastal +0.0485 ≥ +0.02; forest −0.0257 < +0.02;
  savanna −0.0193 → **NO adoptado** (falla forest).

**Decisión: ningún predictor nuevo se adopta; se mantiene el incumbente
`atl3_oni`.** El patrón por bandas es heterogéneo (el gradiente invernal
ayuda en forest/savanna y perjudica en coastal; la interacción, al
revés): con n_test = 20 no hay base para rescatar un subconjunto fuera
del gate pre-registrado, ni para barrer bandas/ventanas hasta encontrar
signo favorable.

## Limitaciones

- **n_test pequeño:** 20 años por banda; el Δ es un estimador puntual sin
  intervalo (el gate no usa IC bootstrap). Entrenamiento expansivo de
  18 a 37 años para 3-4 parámetros por modelo.
- **Colinealidad:** descriptivo sobre las filas del split 2020
  (1983-2020): r(G_DJF, G_MAM) = 0.55 (persistencia estacional),
  r(G_MAM, ATL3_MJ) = −0.46 (MAM comparte mayo con MJ y la cuenca con
  ATL3), r(ATL3_MJ, ONI_MJ) = −0.37. Los coeficientes individuales no son
  interpretables como efectos aislados.
- **Ventana y proxy truncado:** la evaluación acaba en 2020 porque la SST
  local acaba ahí (CHIRPS 2021-2024 no es evaluable con estos
  predictores), y el gradiente es el **proxy truncado** de arriba, no el
  AMM/SSTID canónico de Bello & Li: el resultado negativo no refuta el
  mecanismo del paper en el Sahel (r = 0.65 allí); refuta su adopción,
  con esta caja truncada y este gate, para la lluvia JJAS de Ghana por
  bandas de latitud. Otro objetivo (Sahel estricto) u otra caja exigiría
  una feature nueva, no un barrido sobre esta.
- La descomposición ONI+/ONI− se aplica sobre la media MJ (no mes a
  mes), y la climatología es de la serie de caja mensual (equivalencia
  con la anomalía por celda bajo máscara de tierra estática).
