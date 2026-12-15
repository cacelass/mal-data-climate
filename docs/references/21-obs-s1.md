# 21 — Capa de observación por depresión (S1/DW/DSWx): onset, persistencia y desacuerdo entre proxies

> **Estado (OBS-001): capa implementada y verificada con fixtures
> sintéticas etiquetadas. NO hubo lectura real** (ver «Intento de lectura
> real»): falta token Earthdata/GEE. Nada de lo que sigue es validación
> contra observaciones reales.

Código: `mal_data_climate/ml/s1_observations.py` · Tests:
`tests/test_s1_observations.py` (sin red; autocontenido, no modifica
`terrain_derived` ni `hydrology`: los polígonos llegan como rejilla de
etiquetas del llamador).

```bash
uv run python -m mal_data_climate.ml.s1_observations --demo   # fixture SINTÉTICA etiquetada
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_s1_observations.py -q -p no:cacheprovider --no-cov
uv run ruff check mal_data_climate/ml/s1_observations.py tests/test_s1_observations.py
uv run mypy --strict mal_data_climate/ml/s1_observations.py
```

---

## Método

Entrada: una clasificación binaria de agua por píxel en el tiempo
(``water (T,H,W)``), una máscara de validez por píxel y pase
(``valid``: nubes en óptico, nodata/speckle en S1), una rejilla de
etiquetas de depresión (0 = fondo, >0 = polígono; p. ej. la salida de
``terrain_derived.classify_depressions`` o polígonos de charca) y las
fechas de los pases (estrictamente crecientes, **revisita irregular**).

Por polígono y pase, la fracción de agua es
``píxeles agua-válidos / píxeles válidos`` del polígono. Si la
cobertura válida cae bajo ``min_valid_fraction`` (defecto 0.50), ese
pase es **ausente** (`None`): ni húmedo ni seco — una nube sobre el
óptico no afirma que no haya agua.

Definiciones de indicadores (``ObservationConfig``, todo configurable):

| Indicador | Definición |
|---|---|
| Pase húmedo | fracción de agua del polígono ≥ `water_fraction_threshold` (defecto 0.20) |
| `onset_date` | fecha del primer pase húmedo |
| Racha | pases húmedos consecutivos sin pase seco válido intermedio; los ausentes **no rompen** la racha |
| `max_persistence_days` | máximo sobre rachas de `(último pase húmedo − primero).days + 1` |
| `n_activations` / `activations_per_year` | nº de rachas / años de span observado (`days/365.25`; con un solo pase, span = 1 año) |
| `wet_fraction` | fracción de pases válidos húmedos (frecuencia temporal) |
| `mean_water_fraction` | media de la fracción espacial de agua sobre pases válidos |
| `temporal_water` | binario para el desacuerdo: `n_activations > 0` |

**Persistencia entre pases irregulares (inferencia explícita).** Entre
dos pases húmedos separados por ≤ `max_gap_days_for_continuity` días
(defecto 32) se *infiere* agua continua; un hueco mayor abre racha
nueva. La duración reportada es una **cota inferior inclusiva**: se
afirma al menos el span entre el primer y el último pase húmedo (+1
día inclusivo). El agua pudo empezar después del pase seco anterior y
acabar antes del siguiente seco — el verdadero onset está censurado
entre ambos pases, y así debe leerse. Dos consecuencias honestas: un
episodio más corto que la revisita (6-12 días) puede caer entero entre
pases y no existir para esta capa; y una racha de un solo pase vale
1 día, no «detectada con duración desconocida».

### Suelo de detección: `below_detection`, nunca inventado

Por defecto se aplica el mínimo del producto **OPERA DSWx-S1**
(DOI 10.5067/OPDSWS1-L3V1, 30 m, revisita 6-12 días): área > 3 ha
(30 000 m², ``DSWX_MIN_AREA_M2``) **y** ancho > 200 m
(``DSWX_MIN_WIDTH_M``). Todo polígono bajo cualquiera de los dos suelos
se marca `below_detection` (con motivos
`area_below_min_detectable` / `width_below_min_detectable`) y **todos**
sus indicadores de agua quedan a `None`: ni onset, ni persistencia, ni
fracciones. Afirmarlos sería inventar señal por debajo de lo que el
producto puede resolver (píxeles mixtos en el borde).

El ancho efectivo es el explícito (`widths_m`) si se da; si no, el lado
menor de la caja envolvente × tamaño de píxel (proxy documentado, no el
círculo inscrito).

El suelo es configurable porque la literatura S1 baja mucho más que el
producto DSWx, a base de series propias a 10 m:

| Fuente | Qué afirma | Suelo |
|---|---|---|
| OPERA DSWx-S1 (producto) | clasificación de agua 30 m operativa | **>3 ha y >200 m** |
| Slinski et al. 2025 (APWC Landsat+S1) | detecta agua en 22/22 charcas; supera a GSW en temporales | **falla <1 ha** (`SLINSKI_DETECTION_FLOOR_M2`) |
| Randriamihaja et al. 2025 (S1 por polígono) | indicadores onset/duración/frecuencia por polígono | **<0.04 ha** no detectable (`RANDRIAMIHAJA_DETECTION_FLOOR_M2` = 400 m²) |
| Dynamic World (óptico 10 m) | clase agua por píxel (100 m²) muy frecuente | sin mínimo de polígono comparable al DSWx; Khare et al. 2025: su GSWE discrepa del GSWE Landsat en >50 % de ocurrencia |
| Dieng et al. 2024 | WRF-Hydro vs S1: ~96 % de concordancia de presencia | validación de modelo, no detección de charca pequeña |

Ojo a la lectura cruzada: bajar `min_area_m2` a 400 m² con píxeles de
30 m (900 m²) es absurdo — hacen falta píxeles de ~10 m y un método
propio tipo Randriamihaja. El defecto honesto para DSWx a 30 m es 3 ha,
y con él **la mayoría de charcas de malaria (decenas-cientos de m²)
quedan `below_detection`**: esa es la consecuencia operativa principal
de esta capa para el Centinela, no un defecto de implementación.

### Matriz de desacuerdo GSW vs temporal

Por depresión, el proxy estático GSW (occurrence media del polígono,
`gsw_water` si ≥ `gsw_occurrence_threshold`, defecto 0.10) se cruza con
el temporal (`temporal_water`). Categorías de `proxy_agreement`:
`acuerdo_agua`, `acuerdo_seco`, `solo_GSW`, `solo_DSWx` (y
`below_detection`, excluida de las tasas). `compute_disagreement`
reporta conteos y `agreement_rate`/`disagreement_rate` globales y por
bioma sobre los **comparables** (detectables con categoría asignable).

El umbral GSW manda: occurrence es «% del tiempo con agua vista en
~4 décadas de Landsat», así que 0.10 captura agua recurrente y 0.50
solo agua casi permanente. Es configurable precisamente porque Khare
et al. muestran que dos proxies «agua» discrepan >50 % según cómo se
construyan; esta matriz existe para medir ese desacuerdo en nuestras
depresiones, no para esconderlo tras un único proxy.

---

## Intento de lectura real (acotado, 2026-12-15)

**Lectura real: NO realizada.** Literalidad del intento:

1. La metadata de la colección `OPERA_L3_DSWX-S1_V1`
   (`C2949811996-POCLOUD`) en CMR/Earthdata es pública y localiza
   granules con banda `B01_WTR.tif` en el bucket
   `podaac-ops-cumulus-protected`.
2. Un `HEAD` sin credenciales respondió **HTTP 303** a una URL firmada
   de CloudFront, y al seguirla para leer un tile pequeño respondió
   **HTTP 401 «HTTP Basic: Access denied»**: el asset exige login
   Earthdata. Dynamic World se sirve vía Google Earth Engine, también
   con credencial de proyecto.
3. En este entorno no existe ninguna credencial (0 variables de entorno
   tipo Earthdata/GEE comprobadas por nombre). **No se usó ninguna
   credencial que no exista.**

El camino real queda listo e inyectable: `make_cog_series_reader` lee
COGs por rangos con rasterio (import perezoso) y clasifica la banda con
`classify_water_band(values, water_values=…, nodata_values=…)`, donde el
mapeo valor→clase lo fija el llamador según el ATBD de la versión
concreta (no se hardcodea ningún producto). Con token, el llamador
resuelve las URLs firmadas (o pasa un `opener` propio) y la serie entra
directa en `compute_observation_layer`. Los tests ejercitan ese lector
con un opener falso, sin red.

---

## Demo sintética (salida literal)

```bash
$ uv run python -m mal_data_climate.ml.s1_observations --demo
DEMO SINTÉTICA — fixture inventada en código (5 depresiones, revisita 6 días, 2024; pase 10 inválido)
ESTO NO es una lectura real: no hay S1/DW/DSWx reales. Sólo verifica la capa de observación.
Config: umbral agua=0.20, cobertura válida≥0.50, continuidad≤32 días, suelo DSWx 3 ha/200 m, GSW occurrence≥0.10 = agua (proxy estático).

Indicadores por depresión (persistencia = cota inferior inclusiva entre pases húmedos):
  D1 biome=guinean area_ha=9.00 status=detected onset=2024-01-31 persistencia_max_dias=55 activaciones=2 activaciones/año=2.029 wet_fraction=0.250 mean_water_fraction=0.250 gsw=0.650 proxy=acuerdo_agua
  D2 biome=sudan area_ha=9.00 status=detected onset=- persistencia_max_dias=0 activaciones=0 activaciones/año=0.0 wet_fraction=0.000 mean_water_fraction=0.000 gsw=0.020 proxy=acuerdo_seco
  D3 biome=sudan area_ha=9.00 status=detected onset=- persistencia_max_dias=0 activaciones=0 activaciones/año=0.0 wet_fraction=0.000 mean_water_fraction=0.000 gsw=0.550 proxy=solo_GSW
  D4 biome=guinean area_ha=0.36 status=below_detection motivos=area_below_min_detectable,width_below_min_detectable onset=- persistencia=- activaciones=- wet_fraction=- proxy=below_detection
  D5 biome=sahel area_ha=9.00 status=detected onset=2024-03-07 persistencia_max_dias=55 activaciones=1 activaciones/año=1.015 wet_fraction=0.167 mean_water_fraction=0.167 gsw=0.010 proxy=solo_DSWx

Matriz de desacuerdo GSW (estático) vs temporal DW/DSWx:
  ALL: n_total=5 comparable=4 below_detection=1 sin_proxy=0 acuerdo_agua=1 acuerdo_seco=1 solo_GSW=1 solo_DSWx=1 agreement_rate=0.500 disagreement_rate=0.500
  guinean: n_total=2 comparable=1 below_detection=1 sin_proxy=0 acuerdo_agua=1 acuerdo_seco=0 solo_GSW=0 solo_DSWx=0 agreement_rate=1.000 disagreement_rate=0.000
  sahel: n_total=1 comparable=1 below_detection=0 sin_proxy=0 acuerdo_agua=0 acuerdo_seco=0 solo_GSW=0 solo_DSWx=1 agreement_rate=0.000 disagreement_rate=1.000
  sudan: n_total=2 comparable=2 below_detection=0 sin_proxy=0 acuerdo_agua=0 acuerdo_seco=1 solo_GSW=1 solo_DSWx=0 agreement_rate=0.500 disagreement_rate=0.500

Lectura: D4 (0.36 ha) tiene agua sintética siempre pero queda below_detection: con el suelo DSWx las charcas <3 ha (la mayoría de hábitats de Anopheles) no se afirman; bajar el suelo exige método S1 propio (Slinski <1 ha falla; Randriamihaja llega a 0.04 ha) y declararlo.
FIN DEMO SINTÉTICA — pendiente lectura real con token Earthdata/GEE vía make_cog_series_reader.
```

Matriz literal de la demo (global): `acuerdo_agua=1`, `acuerdo_seco=1`,
`solo_GSW=1`, `solo_DSWx=1`, `below_detection=1` (fuera de tasas);
`agreement_rate=0.500`, `disagreement_rate=0.500` sobre 4 comparables.
Por bioma: guinean acuerdo 1.000 (1 comparable + 1 below), sudan 0.500,
sahel 0.000. Es una fixture construida para ejercer las cuatro
categorías — no mide nada del mundo real.

Verificación ejecutada (determinista, sin red): 12 tests en verde,
`ruff check` limpio y `mypy --strict` limpio sobre el módulo (salidas
en el informe de OBS-001; la suite completa no se ejecutó por
instrucción de paralelismo con HYDRO-001).

---

## Limitaciones

- **Revisita irregular (6-12 días en DSWx-S1; 5 días óptico con nubes).**
  El onset es el primer pase húmedo, no el día de formación (censurado
  entre el pase seco anterior y ese). Persistencias cortas entre pases
  son invisibles; la cota inferior inclusiva no debe leerse como
  duración exacta ni compararse con persistencias diarias de modelo
  (``hydrology.py``) sin declarar la censura.
- **Nubes en óptico (Dynamic World).** Pases ausentes: la capa los
  trata como `None` si la cobertura válida del polígono baja del
  umbral, nunca como seco. En estación lluviosa las nubes correlacionan
  con el agua que se quiere ver (sesgo de muestreo temporal).
- **Speckle en S1.** Este módulo no filtra speckle: consume la
  clasificación ya hecha y su máscara de validez. Ruido de speckle,
  vegetación emergente o viento sobre la lámina pueden crear falsos
  agua/seco pase a pase; el umbral de fracción (0.20) amortigua, no
  elimina. Un método propio (estilo APWC/Randriamihaja) temporiza eso
  antes de entregar la serie.
- **Charcas <1 ha invisibles para los métodos que fallan ahí** —
  incluidos, con más razón, los <3 ha del suelo DSWx por defecto. Para
  hábitats de *Anopheles* de decenas de m² hace falta serie S1 a 10 m
  con suelo tipo Randriamihaja (0.04 ha) y validación de campo; esta
  capa los marcará `below_detection` en vez de inventarlos, que es el
  comportamiento correcto hasta tener ese producto.
- **Polígono ≠ lámina.** La fracción de agua depende de cómo se delineó
  la depresión (rejilla ``terrain_derived`` vs contorno de charca): el
  mismo píxel de agua puede ser 80 % de un polígono y 5 % de otro. El
  umbral 0.20 es una convención declarada, no una constante física.
- **GSW occurrence es estático y de ventana larga.** Mezcla décadas,
  regímenes distintos y el sesgo Landsat; su desacuerdo con el temporal
  (categorías `solo_*`) mide también esa incompatibilidad temporal, no
  solo error de clasificación. La tasa depende del umbral elegido.
- **Ancho por caja envolvente** (proxy): polígonos alargados/diagonales
  pueden pasar o fallar el suelo de 200 m de forma distinta que con el
  ancho inscrito real. Para cribado grueso vale; para afirmar el suelo
  DSWx de un polígono concreto, pásese `widths_m` explícito.
- **Sin validación real.** La demo y los tests son sintéticos; el
  lector real está inyectable pero nunca alimentado con un COG real
  (401 sin credenciales, ver arriba).

## Referencias

- Dieng et al. (2024) — WRF-Hydro validado contra Sentinel-1 (~96 %).
- Slinski et al. (2025) — APWC Landsat+S1: 22/22 charcas, falla <1 ha.
- Randriamihaja et al. (2025) — indicadores S1 por polígono; suelo 0.04 ha.
- Khare et al. (2025) — Dynamic World GSWE vs Landsat GSWE: discrepancia >50 %.
- OPERA DSWx-S1, DOI 10.5067/OPDSWS1-L3V1 — 30 m, revisita 6-12 días, mínimo >3 ha y >200 m.
