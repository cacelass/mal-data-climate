# EMB-001 — OlmoEarth real: lectura acotada, stats-pooling y split espacial

Código: `mal_data_climate/ml/olmoearth_real.py`. Tests: `tests/test_olmoearth_real.py` (21 tests, **sin red**: fetch inyectable y fixtures sintéticas). Verificación de esta feature (literal del brief): `OMP_NUM_THREADS=1 pytest tests/test_olmoearth_real.py -q`, `ruff check` y `mypy --strict` sobre el módulo nuevo — los tres en verde. La lectura real de demostración se hizo a mano, fuera de la suite.

## Fuente y URL realmente usada (investigada, no inventada)

Documentación oficial de Ai2 (`docs.olmoearth.allenai.org/exporting-embeddings`) y página del dataset en Source Cooperative (`source.coop/olmoearth/olmoearth-v1-3-embeddings`):

- Store: `s3://olmoearth/olmoearth-v1-3-embeddings/embeddings.zarr`, endpoint `https://data.source.coop`, `skip_signature=True` — **público y anónimo, sin cuenta ni API key**.
- Layout Zarr v3: un grupo `utmNN` por zona (60 zonas); cada zona con array `embeddings (time, band, y, x)` int8 a 10 m, coordenadas `time` (año), `y`, `x`, y attrs `spatial:transform` + `proj:code`. Valores en [-127, 127] cuantizados; **-128 = nodata**. Las primeras 64 bandas son un embedding completo standalone (este piloto lee 64: mitad de bytes).
- Cobertura 2024 global (Sudáfrica excluida; rango 59,5°S–83,6°N). Kumasi cae en **UTM 30N** (bbox entero a lon < 0).
- Licencia OlmoEarth Artifact License: atribución a Ai2 y transmitir la licencia en derivados (sin cambio respecto a DATA-010).

## Lector real acotado (`fetch_real_window` / `read_bounded`)

Reutiliza la maquinaria de DATA-010 importándola (`dequantize`, `validate_tile`, `AOIBBox`/`AOI_KUMASI`, ridge): **nada del spike se ha modificado ni duplicado**. Lo nuevo:

1. **Slice por rangos**: abre el grupo `utm30`, localiza el índice del año 2024 en la coordenada `time`, calcula la ventana (filas/columnas) desde las 4 esquinas del bbox transformadas a UTM y descarga **solo** `embeddings[t, 0:64, r0:r1, c0:c1]` (con `array.sharding_coalesce_max_gap_bytes=0`, como el script oficial, para no fundir peticiones fuera de la ventana).
2. **UTM en matemática pura** (series de Snyder, error < 1 m en zona): el módulo no necesita `pyproj` ni `rasterio`, solo el extra `olmoearth` (`zarr>=3`, `obstore`).
3. **Contador de bytes en el fetch**: `read_bounded` devuelve los bytes que el backend entregó para el slice (`nbytes` descomprimidos de la ventana: el tráfico comprimido en red no es observable desde la API de zarr y no se inventa la cifra).
4. **Cobertura**: si el tile devuelto es todo `-128`, `validate_tile` (del spike) lanza `TileNotCoveredError` — año/AOI sin cobertura, nunca un tile fingido.
5. **Timeout del demo**: la lectura corre en un hilo daemon con plazo (30 s por defecto); si expira, el demo imprime el motivo literal y cae al sintético etiquetado.

### Lectura real manual (evidencia fuera de tests)

Probe mínimo junto a Kumasi (`bbox=-1.64,6.66,-1.62,6.68`, ~2,2×2,2 km, 2024, 64 bandas), ejecutado a mano contra el store:

```
PROBE REAL ok shape=(223, 224, 64) dtype=int8 bytes=3196928 latency=4.41s
nodata_fraction=0.0000 min=-127 max=127
```

Es decir: **lectura real verificada** — el tile no es todo `-128` (cobertura completa en esa ventana), des-cuantiza y hace stats-pooling sin error (celdas de 50 px: grid 4×4 en el probe). El `demo` contra el AOI completo (~50×39 km, ~1,25 GB descomprimidos a 64 bandas) **no terminó en su plazo de 30 s** y lo dijo literalmente:

```
LECTURA REAL NO disponible: TimeoutError: sin respuesta en 30s (lectura real abortada por plazo del demo)
probe conectividad endpoint: ok=False detalle=HEAD https://data.source.coop -> HTTP 400
```

(el `HEAD` a la raíz del endpoint devuelve 400: el probe es solo diagnóstico; la lectura S3 por rangos anterior sí funcionó).

Repetida la ventana completa del AOI **sin el plazo del demo** (llamada directa a `fetch_real_window`), la lectura sí termina — el plazo de 30 s del demo se quedó apenas corto:

```
FULL AOI REAL ok shape=(3885, 5010, 64) bytes=1245686400 latency=36.6s nodata=0.0000
stats_pool(500px) grid=(7, 10) cells=(70, 64) valid_mean=1.000
```

**Bytes reales leídos y confirmados: 3.196.928 en el probe mínimo y 1.245.686.400 en la ventana completa del AOI** (`nbytes` descomprimidos del slice a 64 bandas), cobertura total (`nodata_fraction=0`, `valid_fraction=1,0` en las 70 celdas de ~5 km). El tile real, por tanto, no es todo `-128`: hay cobertura 2024 plena sobre Kumasi.

## Stats-pooling (Corley 2026)

DATA-010 pooleaba media/std. Aquí `stats_pool`/`stats_table` aplican **min/max/mean/std por dim** sobre el tile des-cuantizado (Corley 2026: stats-pooling supera a la media sola en split espacial, +6 %), por bloques de filas de celdas para no materializar la ventana en float32. Celdas todo-nodata -> NaN con `valid_fraction=0` (heredado del spike); el borde que no llega a celda completa (~5 km) se recorta, como en DATA-010.

## Evaluación: split ESPACIAL por bloques (la puerta)

Comparación con la misma tarea de DATA-010 para no mover la portería: fracción de agua permanente sintética dicotomizada (`>= 0,5`, prevalencia 0,49; 49/100 celdas positivas) sobre el store sintético del spike (celdas de 60 px sobre 600×600, grid 10×10).

- **Baseline topográfico**: features simples del spike (elevación media/std, pendiente, rugosidad) **+ pendiente de Horn y TWI de `terrain_derived` (RES-001)** pooleados a celda (6 columnas; si scipy faltara, quedan las 4 del spike).
- **Candidato**: baseline + embedding stats-pooling (16 dims × 4 estadísticas = 64 columnas en sintético; con el tile real serían 64 dims × 4).
- **Modelo**: ridge estandarizado (α=1 fijo, del spike) con predicción recortada a [0,1]; métricas sobre predicciones **out-of-fold**. `AUC` por Mann-Whitney con empates; `Brier skill` contra la prevalencia.
- **Split espacial**: bloques de 2×2 celdas asignados enteros a folds (ningún bloque se parte; n folds=5, semilla fija). El split **aleatorio** se calcula solo para reportar el gap.

### Resultados (salida literal del demo, fuente sintética etiquetada)

| Split | AUC baseline | AUC base+emb | ΔAUC | Brier skill base | Brier skill base+emb | ΔSkill |
|---|---|---|---|---|---|---|
| **Espacial (bloques)** | 0,911 | 0,883 | **−0,028** | 0,498 | 0,440 | −0,058 |
| Aleatorio (solo diagnóstico) | 0,914 | 0,945 | +0,031 | — | — | — |

**Gap random-vs-espacial = Δ aleatorio − Δ espacial = +0,060.** Lectura: con split aleatorio el embedding *parecería* útil (+0,031, justo sobre el umbral 0,03); con split espacial por bloques el signo se invierte (−0,028). La ganancia aparente era fuga por autocorrelación espacial entre celdas vecinas — exactamente el artefacto que el split por bloques existe para eliminar.

### Etiqueta GSW: existe en disco, no usable alineada (literal)

`data/processed/gsw_pc_occurrence_window.npy` existe (1400×1800 uint8, media 0,90, 1,06 % de píxeles > 0), pero **no hay generador ni metadatos de extent/alineación en el repo** (0 referencias en el código) y DATA-011 (materializar el manifest con sha256) sigue `pending`. Sin reproyección de esa rejilla a las celdas UTM30 de 10 m no hay etiqueta alineada honesta; no se inventó la alineación. Por eso la tarea de esta evaluación es la sintética de DATA-010, y el Δ real queda pendiente de ese paso (ver «Qué falta»).

## Veredicto en código (`decide_verdict_real`)

Extiende `decide_verdict` de DATA-010 a la fuente real: **GO solo si ΔAUC espacial ≥ 0,03 Y fuente = real**. Salida literal de esta corrida:

```
verdict=NO-GO | fuente='synthetic': evidencia sintética no autoriza adopción (solo pipeline/gate) | ΔAUC espacial=-0,028 < umbral 0,03: ganancia espacial insuficiente
```

Doble motivo, ambos en código: (1) la evaluación corre sobre el sintético etiquetado (no autoriza adopción aunque el Δ fuera grande); (2) aun con fuente real, Δ espacial = −0,028 < 0,03 → la puerta fallaría igual.

## Dependencias

Extra opcional nuevo en `pyproject.toml`: `olmoearth = ["zarr>=3", "obstore"]` (nada más tocado). `uv lock` añadió solo `zarr 3.4.2`, `obstore` y sus transitivas (`donfig`, `google-crc32c`, `msgspec`, `numcodecs`); `uv sync --extra olmoearth` instaló sin error en este entorno. Sin el extra, el lector degrada al backend inyectable con el motivo literal (rama cubierta por test con monkeypatch del seam `_missing_backends`).

## Qué NO sustituye (heredado de DATA-010, sin cambios)

Lluvia/temperatura (vector anual pooled, sin timing intra-anual: Herzog 2025 — no sirve para dinámica mensual; solo covariable estática), DEM de 30 m (no da elevación ni pendientes hidrológicas), ni agua efímera sub-10 m.

## Limitaciones

- La batería de evaluación es sintética (n=100 celdas): el Δ medido prueba la puerta y el gap random/espacial, **no** la utilidad real del embedding; la adopción exige repetir con etiqueta GSW alineada a celdas UTM30 y fuente real.
- α del ridge fijo (1,0 sobre features estandarizadas), sin selección por CV anidado; con 100 celdas y 64 columnas de embedding, el candidato va cargado de varianza (parte del Δ negativo).
- Bytes contados = `nbytes` descomprimidos del slice de zarr; el coste en red (comprimido) no se observa desde la API.
- El demo con el AOI completo no cabe en su plazo por defecto de 30 s (la ventana real tardó 36,6 s): el fallback sintético etiquetado es el comportamiento correcto a ese plazo; `--timeout 120` sí la completa.
- La UTM pura asume una sola zona (la del borde oeste, como el export oficial de Ai2): un AOI que cruce de zona necesita una lectura por zona.

## Qué falta para un GO real

1. Materializar la etiqueta GSW occurrence agregada a las **mismas celdas UTM30 (~5 km)** que el stats-pooling (reproyección; DATA-011 sigue pendiente y la ventana actual carece de metadatos de alineación).
2. Repetir `evaluate_models` con tile real + esa etiqueta: GO solo si ΔAUC espacial ≥ 0,03 con fuente `real` (la puerta ya está en código). La lectura real de la ventana ya está verificada (1.245.686.400 bytes, cobertura total): solo falta la etiqueta alineada.
