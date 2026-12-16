# Split literal 2000-2018 / 2019-2024 sobre la serie real 2000-2024 (VAL-004)

Módulo: `mal_data_climate/evaluation/real_split.py` (nuevo; `real_data.py`,
`hindcast.py` y `walk_forward.py` se importan sin tocar) ·
Tests: `tests/test_real_split.py` (15 tests offline; los de datos reales se
saltan si falta `data/`) ·
Datos: caché CHIRPS `.npy` + `data/raw/enso/oni.csv` + DEM/GSW locales (fuera
de git) ·
Reproducir: `uv run python -m mal_data_climate.evaluation.real_split`
(imprime la tabla; `--out ruta.json` escribe el payload, por defecto no
escribe nada en `models/`).

## Serie real usada (procedencia por fichero)

| Pieza | Fichero | Forma / tamaño | Procedencia |
|---|---|---|---|
| Precipitación | `data/raw/chirps/.cache/chirps_monthly_YYYY_MM.npy` | float32 140×100 (0,05°), bbox `[-3.5, 4.5, 1.5, 11.5]`, ~56 KB/mes; 300 ficheros en 2000-2024 (528 en total, 1981-2024), 29 MB de caché | CHIRPS v2.0 mensual (CHC, UC Santa Barbara), acumulación mm/mes; `bbox.json` de la propia caché. sha256 por fichero en `provenance.precip.files_sha256` del payload |
| ENSO | `data/raw/enso/oni.csv` | 11.691 B, 924 filas de dato (1950-01..2026-10) | ONI de NOAA CPC (`oni.ascii.txt`); triadas DJF..NDJ asignadas a su mes central. sha256 `b792b7b2…` coincide con `data/raw/manifest.json` |
| DEM (contexto) | `data/raw/dem/ghana_dem_glo30.tif` | 18.001×25.201 px int16, 921.361.717 B | Copernicus DEM GLO-30; sha256 `5a94eb9e…` (manifest) |
| GSW occurrence (contexto) | `data/raw/jrc_gsw/ghana_gsw_occurrence.tif` | 20.000×28.000 px uint8, 569.577.750 B | JRC Global Surface Water v1.3 (Pekel et al. 2016); sha256 `b1ff143d…` (manifest) |

La carga reutiliza `evaluation.real_data.load_real_precip` (agrega la media
espacial por bandas de latitud y aplica LOCF solo-pasado si hubiera huecos) y
`align_enso`. Nada de `real_data.py` se ha modificado.

## Huecos

`missing_months = []` y 0 meses imputados en las tres bandas: DATA-011
completó la caché CHIRPS 1981-2024 (86 meses nuevos 2018-04→2024-12 además de
los huecos 2014-2018) y aquí se usan 300 meses contiguos 2000-01..2024-12. No
hubo por tanto nada que rellenar; si en otro entorno faltase algún mes, la
regla sigue siendo la de VAL-003 (LOCF solo-pasado, ningún hueco usa datos
futuros, y los casos con objetivo o predictor imputado se excluyen del score
con `filter_imputed_cases`).

## Split literal

El criterio de VAL-001, literal: **train 2000-01..2018-12 (228 meses), eval
2019-01..2024-12 (72 meses)**. El hindcast corre con orígenes expandentes
dentro del periodo de evaluación (`min_train_months=228`, paso 3 meses como
VAL-002/003):

- 17 orígenes: 2019-01 … 2023-01 (último origen = 300 − 24).
- Objetivos: 2019-01 … 2024-12.
- En cada origen el ajuste usa solo fechas `< origin` (climatología,
  anomalías, regresión y ENSO). Anti-fuga probado perturbando todo lo `>=
  origin` (precipitación +500 mm y ENSO 3,0): los 15 pronósticos del primer
  origen no cambian (`test_perturbing_future_does_not_change_origin_forecast`).
- `run_literal_hindcast` rechaza configs con orígenes u objetivos anteriores a
  2019-01: un walk-forward genérico que evalúe dentro del train no es este split.

## Hindcast 2019-2024: tabla por banda × horizonte

CRPS en mm/mes; skill `S = 1 − CRPS_modelo / CRPS_climatología`; IC95 por
block bootstrap de años completos (200 réplicas, semilla 20240101). n = 17
casos por celda (un origen cada 3 meses).

| banda | h | n | CRPS modelo | CRPS clim | skill | IC95 |
|---|---|---|---|---|---|---|
| coastal | 1 | 17 | 22.2221 | 21.7476 | -0.0218 | [-0.1589, +0.0698] |
| coastal | 3 | 17 | 22.6264 | 22.1882 | -0.0197 | [-0.0450, +0.0822] |
| coastal | 6 | 17 | 27.7983 | 26.9436 | -0.0317 | [-0.0870, +0.0227] |
| coastal | 12 | 17 | 26.2773 | 24.4859 | -0.0732 | [-0.1547, -0.0098] |
| coastal | 24 | 17 | 31.6162 | 29.2692 | -0.0802 | [-0.1918, -0.0214] |
| forest | 1 | 17 | 16.1123 | 13.8034 | -0.1673 | [-0.3951, -0.1076] |
| forest | 3 | 17 | 15.3919 | 13.7816 | -0.1168 | [-0.1648, -0.0669] |
| forest | 6 | 17 | 15.1630 | 13.8104 | -0.0979 | [-0.1659, -0.0280] |
| forest | 12 | 17 | 14.3558 | 12.6443 | -0.1354 | [-0.2477, -0.0541] |
| forest | 24 | 17 | 18.5751 | 16.9377 | -0.0967 | [-0.2015, -0.0392] |
| savanna | 1 | 17 | 14.8708 | 13.0575 | -0.1389 | [-0.3259, -0.0940] |
| savanna | 3 | 17 | 9.6505 | 7.8676 | -0.2266 | [-0.3364, -0.1733] |
| savanna | 6 | 17 | 9.8952 | 8.0963 | -0.2222 | [-0.2575, -0.1781] |
| savanna | 12 | 17 | 9.7138 | 7.5890 | -0.2800 | [-0.4618, -0.2243] |
| savanna | 24 | 17 | 8.2044 | 6.2972 | -0.3029 | [-0.5021, -0.2208] |

Las 15 celdas tienen skill negativo; solo en coastal h1/h3/h6 el IC95 cruza 0.
El modelo directo (anomalía + ENSO) no bate a la climatología en ninguna
banda×horizonte del periodo 2019-2024.

## Skill global, por horizonte y PIT

| Agregado | n | CRPS modelo | CRPS clim | skill | IC95 |
|---|---|---|---|---|---|
| Global 2019-2024 | 255 | 17.4982 | 15.9013 | **-0.1004** | [-0.1257, -0.0662] |

Por horizonte (pool de las tres bandas):

| h (meses) | n | skill |
|---|---|---|
| 1 | 51 | -0.0946 |
| 3 | 51 | -0.0874 |
| 6 | 51 | -0.0820 |
| 12 | 51 | -0.1258 |
| 24 | 51 | -0.1122 |

PIT (10 bins, 0,1): conteos `(8, 9, 19, 30, 30, 52, 36, 14, 24, 33)` = 255,
fracciones `(0.0314, 0.0353, 0.0745, 0.1176, 0.1176, 0.2039, 0.1412, 0.0549,
0.0941, 0.1294)`. No uniforme: déficit en los bins extremos y exceso en el
central (5-6), señal de pronósticos demasiado anchos para lo observado.

## Comparación con VAL-003 y decisión de gate

| Periodo | Skill global |
|---|---|
| VAL-003: 2000-01..2018-03, orígenes expandentes desde 2010-01 | **-0.0532** (referencia del backlog; re-ejecutado hoy −0,0663, doc 26) |
| VAL-004: train 2000-2018 / eval 2019-2024 (literal) | **-0.1004** |

El periodo 2019-2024 **no cambia la conclusión del gate, la refuerza**: el
skill empeora (delta −0,0472 frente a −0,0532; −0,0341 frente al re-run
−0,0663) y sigue muy por debajo del umbral `S < 0.05` de
`references/00-objetivo.md`, que degrada a climatología. Con el split literal,
la respuesta es la misma que en VAL-003: **climatología** para activación
mensual hasta que predictores como EANI o SEAS5-BCSD demuestren `S > 0`.

## Covariables estáticas (contexto, no predictores temporales)

DEM y GSW occurrence leídos a la rejilla CHIRPS con `dem_to_grid`/
`gsw_to_grid` (lectura por franjas, acotada en memoria; ~4 s en esta máquina)
y promediados por banda de latitud. GSW es ocurrencia máxima por celda (% del
tiempo con agua, 0-100); la media de banda promedia esos máximos celda a celda.
No entran en el hindcast: son contexto descriptivo del estrato.

| Banda | Filas | Celdas con dato | Elevación media (m) | Elev. mín-máx (m) | Agua media (%) | Agua máx (%) |
|---|---|---|---|---|---|---|
| coastal | 30 | 2410 | 49.2 | 0.0-444.1 | 39.86 | 100 |
| forest | 50 | 5000 | 208.4 | 0.0-825.4 | 12.86 | 100 |
| savanna | 60 | 6000 | 236.8 | 79.6-688.9 | 12.50 | 100 |

Coherente con la geografía: costa baja y húmeda (más agua superficial), sabana
más alta y seca. La ocurrencia de agua del GSW incluye lagos y ríos (p. ej.
Volta), no disponibilidad de agua para el vector.

## ERA5: lo único del criterio VAL-001 que sigue pendiente

El criterio de VAL-001 pide CHIRPS+ERA5+ENSO+DEM+GSW 2000-2024. Hoy: CHIRPS
completo 2000-2024 ✓, ENSO ✓, DEM y GSW occurrence estáticos ✓ (contexto),
**ERA5 ✗**. No hay ningún fichero ERA5 en `data/raw/` y el loader
`data/download/era5.py` se nutre del Climate Data Store, que exige
credenciales CDS (`CDSAPI_KEY`/`CDSAPI_URL`). Sin esas credenciales no se
puede materializar ERA5 en este entorno: es literalmente la única pieza del
criterio que no se puede hacer ahora. Tampoco se usa la dimensión temporal del
GSW (solo occurrence estático), porque el fichero en disco es el estático.

## Limitaciones

- **Bandas de latitud, no biomas ecológicos.** No existe máscara de
  biomas/Köppen por celda en el repo; `coastal/forest/savanna` son estratos de
  latitud heredados de VAL-003 (nombres de la fixture sintética, por
  comparabilidad).
- **ONI trimestral.** Cada triada CPC (DJF, JFM, ...) se asigna a su mes
  central: el "ONI mensual" es en realidad un índice trimestral repetido, con
  la consiguiente pérdida de resolución temporal.
- **Sin ERA5** (ver arriba): ni SST de ERA5 ni otros predictores del reanálisis
  entran en este hindcast, que usa solo precipitación CHIRPS y ONI.
- **CHIRPS v2.0**, no v3.0. La v3 ya está materializada (doc 26) y da un skill
  general algo menos negativo, pero sigue por debajo del gate; no se mezcla
  versiones en una misma corrida.
- **Orígenes expandentes**: los orígenes de 2023 entrenan con 2019-2022 ya
  dentro del periodo de evaluación (walk-forward estándar). La anti-fuga es por
  origen (nada `>= origin`), no una congelación del modelo en 2018-12.
- **Cobertura por horizonte desigual**: el último origen es 2023-01 (límite
  `n − max_horizon`), así que h=1 evalúa 2019-01..2023-01 mientras h=24 evalúa
  2021-01..2024-12. El bootstrap por años solo remuestrea 6 años de objetivo.
- **n = 17 por banda×horizonte**: IC95 anchos; diferencias finas entre bandas
  no son concluyentes.
