# CHIRPS v3.0 en Ghana: loader por ventana, comparación v2↔v3 y re-ejecución del incumbente (DATA-012)

Módulo: `mal_data_climate/data/download/chirps_v3.py` (nuevo; el loader
v2 `chirps.py` y `evaluation/` no se tocan) ·
Tests: `tests/test_chirps_v3.py` (offline, sin red) ·
Datos: `data/raw/chirps_v3/` (fuera de git: un `.npy` por mes +
`manifest_v3.json` con sha256 por fichero) ·
Demo offline: `python -m mal_data_climate.data.download.chirps_v3 --demo`
(fixture sintética etiquetada)

## Base y rutas verificadas (sondadas, no asumidas)

Funk et al. (2026), *Scientific Data* 13:718 (DOI
10.1038/s41597-026-07096-4); datos DOI 10.15780/G2JQ0P. CHIRPS v3
corrige la subcaptación de v2.0 —media global mensual 77,6 mm/mes
frente a 70,9 en v2 según el paper— y mejora varianza y extremos; la
producción v2 termina tras dic-2026, así que v2→v3 es un cambio de
versión obligado, no una mejora opcional. Sin gauges en esta feature:
todo lo de abajo es **consistencia interna** entre versiones sobre
Ghana, no validación absoluta contra pluviómetros.

Sonda ejecutada el 2026-12-15 (HEAD con timeout corto; una sonda
previa a `chirps-v3.0.2024.01.cog` había dado 404, al repetirla da 200,
así que el 404 previo fue transitorio del servidor, no de la ruta):

| Ruta | HTTP | Tamaño | Decisión |
|---|---|---|---|
| `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/global/cogs/chirps-v3.0.YYYY.MM.cog` | 200 (2024.01, 2024.12, 1982.01, 1981.01, 2025.12, 2026.01) | 29 435 658 B (2024.01) ≈ 28–29 MiB/mes | **USADA**: lectura por ventana con rasterio (range requests), sin bajar el global |
| `https://data.chc.ucsb.edu/products/CHIRPS/v3.0/monthly/africa/tifs/chirps-v3.0.YYYY.MM.tif` | 200 (2024.01) | 4 909 084 B ≈ 4,7 MiB/mes | Alternativa implementada (`product="tif_africa"`, secuencial con pausa de cortesía 1 s y borrado del tif tras el recorte); no necesaria al existir el COG |
| `.../monthly/global/cogs/chirps-v3.0.2024.01.tif`, `.../monthly/africa/cogs/...`, `.../monthly/africa/chirps-v3.0.2024.01.tif`, `.../global_monthly/cogs/...` | 404 | — | Descartadas |

Producto real comprobado abriendo el COG (2024.01, 2024.07, 1982.01):
7200×2400 px, float32, 0,05°, origen lon −180 / lat 60, EPSG:4326, sin
tag nodata (centinela −9999, como en v2). La ventana de Ghana
`[-3.5, 4.5, 1.5, 11.5]` sale **140×100**, pixel a pixel alineada con
la caché v2 de VAL-003 (mismo `bbox_window`), así que v2 y v3 son
comparables celda a celda sin remuestreo. El tif de África
(1500×1600, origen −20/40) recorta a los mismos valores (media de
Ghana 2024.01 idéntica a 10 decimales en ambas rutas).

Unidades: el mensual guarda la **acumulación del mes en mm** (total,
no mm/día), igual que v2. Verificado por magnitud sobre Ghana:
2024-07 (húmedo) media ≈ 118 mm; 2024-01 (seco) ≈ 10 mm.

Nota de coordenadas (heredada, no introducida aquí): `bbox_window`
redondea hacia abajo y, como el origen del producto cae en un borde de
pixel con resolución 0,0500000007°, la ventana queda una fila al norte
del borde exacto del bbox (centros reales del transform
≈ 11,525…4,575° lat / −3,525…1,425° lon). La caché v2 tiene el mismo
desplazamiento. La agregación por bandas reutiliza
`evaluation.real_data.grid_latitudes` (etiqueta 11,475…4,525°), la
misma que VAL-003, para que la comparación y el incumbente sean
homogéneos con lo publicado; `window_centres` en el loader devuelve
los centros reales del transform para quien los necesite.

## Materialización

`materialize_chirps_v3(años, out_dir=data/raw/chirps_v3, product="cog_global", workers=4)`:
un `chirps_v3_monthly_YYYY_MM.npy` float32 (140×100, NaN donde el
centinela −9999, ~56 KB/mes) por mes, escritura atómica, reanudable
(los meses presentes no se repiden) y manifiesto
`data/raw/chirps_v3/manifest_v3.json` con sha256 y bytes por fichero,
URL del producto, bbox, forma de rejilla, huecos declarados y fecha.
Un mes que agota los reintentos queda como hueco en el manifiesto,
nunca como silencio.

- Rango materializado: **1982-01 … 2024-12** (516 meses pedidos).
- Huecos: **ninguno** (manifiesto con `gaps: []`).
- Volumen: **28 962 048 B ≈ 27,6 MiB** en disco (516 ficheros, ~56 KB
  cada uno), frente a ~15 GB si se bajaran los 516 COG globales enteros
  (~29 MiB/mes).
- sha256: el manifiesto lleva uno por fichero; resumen por año en la
  tabla de abajo (primeros/últimos dígitos) y hash completo en
  `manifest_v3.json`. **Verificado fichero a fichero** (516/516 sha256 y
  tamaños coinciden con el manifiesto).

sha256 por año (agregado = sha256 de los 12 sha256 mensuales concatenados,
16 hex; primero/último = prefijo del sha256 de enero/diciembre; los 516
hashes completos están en `manifest_v3.json`):

| Año | n | sha256 agregado (16 hex) | primer mes | último mes |
|---|---|---|---|---|
| 1982 | 12 | `9040dea6c0dbeedc` | `a0c9c4cbed51` | `054a0fe8e9e3` |
| 1983 | 12 | `5774951563605112` | `fd491aee3610` | `43737276ca03` |
| 1984 | 12 | `844401421577d302` | `89404315cd9f` | `9e025d30cfbb` |
| 1985 | 12 | `81b0581854498698` | `b1d32a5ba5a7` | `339ea15595bf` |
| 1986 | 12 | `262e2a1f9e4a909f` | `063f591e9723` | `215ee8e8418e` |
| 1987 | 12 | `1ea9e31f909a78bb` | `e3c104cc3018` | `025e1b3fcdf6` |
| 1988 | 12 | `7bc105953a5a8e07` | `88153ed39dc4` | `c0d9bad86121` |
| 1989 | 12 | `4521b3d8e3f4e2a0` | `0a39bd5d5a0c` | `12df0187fab3` |
| 1990 | 12 | `1eda9eb6117634a7` | `831325af3882` | `22e557689690` |
| 1991 | 12 | `8a1791c9e1b0ac49` | `bd0b32731d8c` | `7ffe84c160d7` |
| 1992 | 12 | `81259110b5ee72ec` | `83670725c73b` | `c943736100d5` |
| 1993 | 12 | `b3597091e40e6e5f` | `9de973c9c287` | `63d71a2b4dc7` |
| 1994 | 12 | `5ae4090192eb3bb7` | `c88bc5e099c1` | `06045690e189` |
| 1995 | 12 | `bc7c261806f126a8` | `20a4bf620f2e` | `01e89d908a4f` |
| 1996 | 12 | `ea02ff4d90fa571c` | `105e75174404` | `228e84db0c83` |
| 1997 | 12 | `49f972ca48f64994` | `625a6ce47251` | `2e1541b9a31c` |
| 1998 | 12 | `ae3861ea6b0d67dc` | `b8f928ab791e` | `74e374b62ec6` |
| 1999 | 12 | `88601124b39417db` | `ec81e3613045` | `2352e5bba004` |
| 2000 | 12 | `7415ab9dc88bfc33` | `f24433d4cefb` | `3ffa8bf803ae` |
| 2001 | 12 | `9fa989c829f8e010` | `cb0498f0f6b7` | `efe9f7ed1362` |
| 2002 | 12 | `a79afbff02c4a270` | `030656a6dce5` | `c5279edf03ee` |
| 2003 | 12 | `e9bba3b550f8be69` | `3a9c52153f50` | `9a85f0d591eb` |
| 2004 | 12 | `7d7cabe864ce839e` | `fb184afbf70f` | `27bd58859ede` |
| 2005 | 12 | `96fc53a4a599b4f6` | `5a507a426f3a` | `3277c163b6bf` |
| 2006 | 12 | `f8ccbf5fbed58cf5` | `9355d811f8ce` | `fcc50c719eb7` |
| 2007 | 12 | `45db02033d57c061` | `13d1127eef1d` | `cc1830308a03` |
| 2008 | 12 | `1ffebbc987578c98` | `69a266e8751b` | `cb940a75a7dd` |
| 2009 | 12 | `6a60aa3a19d53e60` | `76a08a96cabd` | `208781ef27a0` |
| 2010 | 12 | `b4d1ce47cbdbf341` | `c98db3c2a7da` | `f8c7469236a3` |
| 2011 | 12 | `a9d0e15a6543d6d6` | `12fd2aaf6593` | `0bbfcd94c31f` |
| 2012 | 12 | `5b0bcc3c6318f9e2` | `f2d6cb2e409d` | `769405cb8732` |
| 2013 | 12 | `da4a8f3a8d1097be` | `9525ebf1b4f1` | `55b7c88632cd` |
| 2014 | 12 | `e8cd914a7c437d37` | `7ed48007a704` | `06c55486c9ec` |
| 2015 | 12 | `da1c820a0fdc2a57` | `1ae15b10f24a` | `1fb584cef0eb` |
| 2016 | 12 | `ab103281623e164e` | `7ee7c655288d` | `3674d39062a2` |
| 2017 | 12 | `00eedbc772560d9e` | `dea6ddfe4ff8` | `79327e13774e` |
| 2018 | 12 | `7639e761189d3ebd` | `1fdba437a40e` | `b55deb6d4570` |
| 2019 | 12 | `d3eb91fe80251a0c` | `3bd8bc7bbbe2` | `88728d4463a1` |
| 2020 | 12 | `44994d6eb13f6975` | `d43f86492195` | `aa33c81b4fe6` |
| 2021 | 12 | `d550d0da654bb45d` | `68b4133d75b5` | `2ffc4fd7c46e` |
| 2022 | 12 | `b671fe1c8aef9b11` | `22d17bf92d62` | `d21cc101688e` |
| 2023 | 12 | `066d20888c519489` | `05431572fc31` | `12338a7486c3` |
| 2024 | 12 | `ef7bf9259b7bb264` | `6e3293b5301a` | `58f1ffdd2aa2` |

## Comparación v2 ↔ v3 (consistencia interna, sin gauges)

Agregación por bandas de latitud de VAL-003 (`LAT_BANDS`:
coastal <6,0°, forest 6,0–8,5°, savanna ≥8,5°; medias mensuales en
mm/mes con `biome_monthly_means`). Periodo común de ambas series.
Definiciones (`compare_v2_v3` en el loader):

- **Sesgo % medio** por banda×mes calendario:
  `100·(media_v3 − media_v2)/media_v2` sobre los años con dato en
  ambas versiones.
- **Ratio de std** v3/v2 (ddof=1) en la misma celda banda×mes.
- **Correlación de anomalías JJAS** por banda: anomalías contra la
  climatología mensual calendario de *cada* versión, correlación
  agrupando jun–sep.
- **Hit-rate de terciles** por banda×mes: cada versión se categoriza
  con *sus* terciles del periodo en esa celda; acierto si la categoría
  (bajo/normal/alto) no cambia entre versiones. El resumen JJAS
  agrupa los cuatro meses con los umbrales de cada banda-mes.

Lectura esperada a priori (paper): v3 más húmedo que v2 (sesgo
positivo), std algo mayor (varianza corregida) y anomalías JJAS muy
correlacionadas (mismo fenómeno, distinta calibración). Los números
son los de Ghana, no los globales del paper.

Serie completa 1982-01…2024-12 (516 meses en ambas versiones, sin huecos):
n = 43 años en todas las celdas banda×mes. Medias en mm/mes.

| Banda | Mes | v2 (mm) | v3 (mm) | Sesgo % | Ratio std | Hit terciles |
|---|---|---|---|---|---|---|
| coastal | 01 | 22.7 | 31.1 | +37.2 | 1.664 | 0.884 |
| coastal | 02 | 50.1 | 54.8 | +9.5 | 1.127 | 0.791 |
| coastal | 03 | 116.3 | 126.6 | +8.9 | 1.210 | 0.698 |
| coastal | 04 | 138.8 | 155.0 | +11.7 | 1.078 | 0.884 |
| coastal | 05 | 204.0 | 232.1 | +13.8 | 1.140 | 0.814 |
| coastal | 06 | 261.5 | 305.1 | +16.7 | 1.204 | 0.721 |
| coastal | 07 | 121.8 | 134.2 | +10.2 | 1.106 | 0.884 |
| coastal | 08 | 59.1 | 66.0 | +11.8 | 1.199 | 0.837 |
| coastal | 09 | 119.6 | 120.4 | +0.7 | 1.083 | 0.930 |
| coastal | 10 | 195.9 | 198.1 | +1.1 | 1.098 | 0.814 |
| coastal | 11 | 107.1 | 127.6 | +19.2 | 1.246 | 0.814 |
| coastal | 12 | 46.1 | 56.1 | +21.7 | 1.303 | 0.721 |
| forest | 01 | 10.2 | 14.0 | +36.6 | 2.529 | 0.884 |
| forest | 02 | 31.0 | 36.7 | +18.6 | 1.286 | 0.907 |
| forest | 03 | 95.9 | 105.2 | +9.7 | 1.100 | 0.744 |
| forest | 04 | 130.0 | 143.2 | +10.1 | 0.931 | 0.767 |
| forest | 05 | 148.1 | 163.1 | +10.1 | 1.153 | 0.698 |
| forest | 06 | 177.5 | 202.0 | +13.8 | 1.124 | 0.814 |
| forest | 07 | 143.3 | 148.2 | +3.4 | 0.932 | 0.791 |
| forest | 08 | 108.5 | 116.8 | +7.7 | 1.125 | 0.837 |
| forest | 09 | 186.5 | 192.7 | +3.3 | 0.962 | 0.860 |
| forest | 10 | 161.3 | 167.4 | +3.7 | 0.970 | 0.628 |
| forest | 11 | 47.0 | 53.8 | +14.5 | 1.243 | 0.791 |
| forest | 12 | 16.2 | 21.2 | +30.4 | 1.883 | 0.721 |
| savanna | 01 | 1.6 | 1.2 | -27.5 | 3.910 | 0.674 |
| savanna | 02 | 4.7 | 6.2 | +31.7 | 2.526 | 0.791 |
| savanna | 03 | 26.4 | 31.6 | +19.7 | 1.491 | 0.837 |
| savanna | 04 | 67.5 | 74.8 | +10.8 | 1.189 | 0.698 |
| savanna | 05 | 108.9 | 117.8 | +8.2 | 1.123 | 0.884 |
| savanna | 06 | 140.7 | 148.6 | +5.6 | 1.011 | 0.791 |
| savanna | 07 | 178.5 | 186.8 | +4.6 | 1.018 | 0.814 |
| savanna | 08 | 219.2 | 229.9 | +4.9 | 1.058 | 0.907 |
| savanna | 09 | 201.1 | 209.7 | +4.3 | 1.070 | 0.860 |
| savanna | 10 | 89.7 | 92.7 | +3.4 | 1.007 | 0.930 |
| savanna | 11 | 9.2 | 10.7 | +16.4 | 1.632 | 0.930 |
| savanna | 12 | 2.9 | 2.4 | -19.0 | 3.221 | 0.674 |

Lectura: v3 es más húmedo en 34 de 36 celdas banda×mes; las dos
excepciones son meses secos de sabana (ene, dic) con medias de 1–3 mm,
donde el sesgo relativo es ruido. La media global de las tres bandas pasa
de 104,1 a 113,4 mm/mes (+8,9 %), coherente con el +9,4 % del paper
(77,6 vs 70,9 mm/mes). El ratio de std es > 1 en la mayoría de celdas
(varianza también mayor), y se dispara en los meses secos (ene/dic:
1,7–3,9): ahí la señal es débil y el cociente inestable.

Resumen JJAS por banda:

| Banda | Corr. anomalías JJAS | Hit-rate terciles JJAS | n meses JJAS |
|---|---|---|---|
| coastal | +0.9571 | 0.8430 | 172 |
| forest | +0.9506 | 0.8256 | 172 |
| savanna | +0.9731 | 0.8430 | 172 |

El signo de la estación se conserva en las tres bandas (correlación de
anomalías ≥ 0,95): v3 no cambia el fenómeno, recalibra la magnitud.

## Incumbente sobre v3: MJ→JJAS ATL3+ONI y hindcast general

Sin mezclar versiones: en cada corrida, entrenamiento y test son
enteramente v3 (o enteramente v2 en la referencia). Predictores:
ONl de CPC (`data/raw/enso/oni.csv`) y ATL3 desde el OISST local
(`data/raw/sst/`, anomalías con climatología expansiva por split),
maquinaria de `ml.eani_cani.evaluate_observed_walk_forward` —el
incumbente MJ→JJAS de CLIMATE-018— importada, no reimplementada.

### MJ→JJAS (ATL3+ONI), CRPSS por banda tal cual

Misma ventana que la validación v2 (precipitación 2000-01…2018-03,
`min_train_years=8`). La referencia histórica de CLIMATE-018 para
ATL3+ONI fue coastal +0,3102, forest +0,2181, savanna −0,0206, con los
años JJAS 2014/2015/2016 excluidos del score por meses imputados (LOCF)
en la caché v2 de entonces. La caché v2 actual está completa en esa
ventana (0 meses imputados, comprobado con `load_real_precip`), al igual
que la serie v3: la re-ejecución puntúa los **mismos 10 años JJAS de
test (2008–2017)** en ambas versiones, así que la única diferencia es el
predictando. Las cifras de CLIMATE-018 no se reproducen exactamente (la
exclusión de 2014–2016 ya no aplica); la columna v2 re-ejecutada es la
referencia comparable.

| Banda | Modelo | CRPSS v2 (re-run) | CRPSS v3 |
|---|---|---|---|
| coastal | **atl3_nino34** | +0.0875 | **-0.0461** |
| coastal | eani_nino34 | +0.0052 | -0.0874 |
| coastal | cani_nino34 | +0.0721 | -0.0709 |
| coastal | eani_cani_nino34 | -0.0957 | -0.1567 |
| forest | **atl3_nino34** | +0.2541 | **+0.3112** |
| forest | eani_nino34 | +0.1750 | +0.2802 |
| forest | cani_nino34 | +0.2628 | +0.3013 |
| forest | eani_cani_nino34 | -0.0722 | -0.0376 |
| savanna | **atl3_nino34** | -0.0330 | **-0.0103** |
| savanna | eani_nino34 | -0.0446 | +0.0212 |
| savanna | cani_nino34 | -0.0669 | -0.1086 |
| savanna | eani_cani_nino34 | -0.3097 | -0.4035 |

Ranking en v3 (CRPSS mayor = mejor): coastal ATL3+ONI > CANI+ONI >
EANI+ONI > EANI+CANI+ONI; forest ATL3+ONI > CANI+ONI > EANI+ONI >
EANI+CANI+ONI; savanna EANI+ONI > ATL3+ONI > CANI+ONI > EANI+CANI+ONI.
En v2 el líder era ATL3+ONI en coastal y savanna y CANI+ONI en forest
(+0,2628 frente a +0,2541, empate técnico). Solo forest supera
claramente la climatología en ambas versiones; coastal y savanna quedan
en ≈0 o por debajo, y el cambio v2→v3 no es estable en signo entre
bandas (forest y sabana mejoran, coastal empeora).

### Hindcast general walk-forward (ONI), comparables con VAL-003

`evaluation.hindcast.run_hindcast` con la config por defecto de
VAL-003 sobre la misma ventana 2000-01…2018-03 (219 meses, horizontes
1/3/6/12/24, `min_train_months=120`, origen cada 3 meses, `n_boot=200`).
En la referencia histórica v2 el skill global fue **−0,0532** (CRPSS
«−0,053 global» del backlog); re-ejecutado hoy da −0,0663 (misma
conclusión, no idéntico: la maquinaria y la caché han cambiado desde
VAL-003). Ambos por debajo del umbral 0,05 del gate: climatología.

| Versión | Skill global | CRPS modelo | CRPS climatología | n casos |
|---|---|---|---|---|
| v2 (re-run) | -0.0663 | 19.7179 | 18.4924 | 390 |
| v3 | -0.0452 | 19.1356 | 18.3081 | 390 |

Sobre v3 el skill sigue siendo negativo (−0,0452): el hindcast general
no supera a la climatología con ninguno de los dos productos en esta
ventana.

### Decisión

**Decisión: v3 se adopta como producto de datos (es la sucesora
obligada: v2 termina tras dic-2026 y la serie de Ghana ya está
materializada con manifiesto y sha256), pero no se cambia el modelo ni
se declara v3 superior para predicción.**

- El cambio v2→v3 en Ghana es una recalibración húmeda (+8,9 % de media;
  +9,4 % en el global del paper) que **preserva la señal estacional
  JJAS** (correlación de anomalías ≥ 0,95; hit-rate de terciles ≥ 0,83).
  Es un producto válido para re-derivar climatologías.
- El incumbente MJ→JJAS (ATL3+ONI) **no mejora de forma estable** al
  cambiar el predictando: forest +0,2541→+0,3112, coastal
  +0,0875→−0,0461, savanna −0,0330→−0,0103 (v2 re-ejecutado vs v3). En
  coastal y sabana queda en ≈0 o negativo: climatología.
- El hindcast general walk-forward sigue **negativo** en ambos productos
  (−0,0663 v2, −0,0452 v3), por debajo del umbral 0,05 del gate.
- Regla operativa: el loader v3 es **separado** de `chirps.py` (v2) y
  ninguna serie mezcla versiones. Cualquier cambio de producto en el
  pipeline exige re-entrenar y re-evaluar entero, etiquetado con su
  versión. v2 se conserva como referencia de VAL-003.

## Limitaciones

- Sin gauges: la comparación v2↔v3 mide cambio de producto, no
  exactitud. Que v3 sea «más húmedo» es coherente con el paper, pero
  aquí no se valida contra ninguna observación independiente.
- Las bandas son estratos de latitud (no biomas ecológicos), heredados
  de VAL-003 porque no existe máscara de biomas en el repo.
- La etiqueta de latitudes de VAL-003 está desplazada ~0,05° respecto
  a los centros reales del transform (ver «Nota de coordenadas»);
  afecta igual a v2 y a v3, así que no contamina la comparación, pero
  sí la interpretación geográfica fina de los bordes de banda.
- El incumbente MJ→JJAS tiene pocos años de test (n = 10: 2008–2017 en
  ambas versiones): los CRPSS por banda son ruidosos y no deben leerse
  como ranking fino de modelos.
- El rango 1982–2024 se eligió por corresponder al periodo del
  producto verificado y al de la caché v2 (1981–2024 en disco); el
  producto entrega también meses fuera de ese rango (1981 y 2025+
  responden 200) que no se materializaron.
