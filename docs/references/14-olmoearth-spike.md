# DATA-010 — Spike OlmoEarth: embeddings anuales como covariate estático

Código: `mal_data_climate/ml/olmoearth_spike.py`. Tests: `tests/test_olmoearth_spike.py` (sin red).

## Qué se evaluó (y qué no)

Embeddings anuales precomputados **públicos y anónimos** de OlmoEarth (Allen Institute for AI) en Source Cooperative: Zarr por zona UTM, 10 m, 128 dims int8 cuantizadas en [-127, 127] con -128 = nodata; cobertura global 2023–2025 (Ghana en UTM 30N/31N). Las primeras 64 dims bastan para el spike (`N_DIMS_REAL=64`).

NO se usó el Studio/API custom (requiere key bajo petición) ni inferencia ViT propia. Solo lectura del artefacto precomputado.

## AOI de referencia

Entorno de Kumasi, Ghana, año 2024: bbox WGS84 `(-1.85, 6.50, -1.40, 6.85)`, ~1.900 km² (≤ 2.000 km², verificado en test).

## Pipeline

1. **Lectura inyectable** (`read_tile(fetch, bbox, year)`): cuenta bytes leídos (`nbytes` del tile) y latencia wall-time. La lectura real (`fetch_real_tile`) exige backend `zarr`/`obstore` y URL de store; sin ellos declara literalmente la imposibilidad. El test inyecta un `fake_fetch` — la firma es el seam mockeable.
2. **Des-cuantización** antes de promediar: `q → (|q|/127.5)² · sign(q)` a float32. `-128` se enmascara a NaN **antes** de cualquier media.
3. **Verificación de tile**: si el tile es todo `-128` (`validate_tile`), se lanza `TileNotCoveredError` — año/AOI no cubierto por el store. Celdas concretas todo-nodata quedan NaN con `valid_fraction=0` (no se inventan valores).
4. **Pooling** a celdas de ~5 km (500 px de 10 m; en sintético `cell_px` reducido): media y std por dim ignorando NaN → tabla `(n_cells, 2·D)`.

## Tarea de comparación (sin ambigüedad)

Tarea pretextual **sintética y reproducible**, misma etiqueta para ambos candidatos: predecir por celda de ~5 km la **fracción de agua permanente sintética**, generada desde un latente conocido (logística de elevación + humedad por celda en `make_synthetic_store`).

- **Baseline (features propias)**: media/std de elevación del DEM sintético, pendiente media y rugosidad por celda.
- **Candidato**: embeddings pooled (media+std de las dims sintéticas).
- **Modelo**: ridge con CV de 5 folds (numpy, sin sklearn: el spike no añade dependencias), R² medio del mejor alpha.

Esto demuestra el pipeline y la puerta de decisión; **no** demuestra utilidad en datos reales (la etiqueta sintética es conocida por construcción). Un "go" real exige repetir la comparación con el tile real y una etiqueta real (p. ej. GSW).

## Coste y veredicto NO-GO (en código)

`decide_verdict(SpikeMetrics)`: hay **GO** solo si (a) el embedding bate al baseline (ΔR² > tolerancia 0,02) **o** lo iguala con menor o igual coste (bytes leídos) que el raster del baseline, **y** (b) la fuente es `real`. Con datos sintéticos el veredicto es siempre NO-GO para adopción. Se miden: bytes leídos (contados en la lectura), memoria pico aproximada (suma de `nbytes` de tile crudo + des-cuantizado + tabla pooled) y latencia (lectura + pooling).

## Qué NO sustituye (explícito)

- **Lluvia/temperatura**: el embedding es un vector anual pooled — sin unidades físicas, sin timing intra-anual, sin forzamiento climático. No puede alimentar un modelo climático ni explicar estacionalidad.
- **DEM 30 m**: 10 m de embedding no dan elevación ni pendientes hidrológicas.
- **Agua efímera sub-10 m**: un vector anual a 10 m no resuelve charcas estacionales; eso sigue siendo trabajo del pipeline de hábitat (ENPEU/GSW).

Solo es candidato a **covariate estático** (p. ej. contexto de paisaje por celda).

## Licencia

OlmoEarth Artifact License: atribución a Ai2; los derivados deben transmitir la licencia y no pueden redistribuirse sin ella. No choca con un SDSS de malaria (uso interno de decisión), pero cualquier publicación/redistribución debe cumplirla.

## Lectura real vs sintética en este entorno

Verificado: `zarr` y `obstore` **no están instalados** (y no se pueden añadir sin tocar `pyproject.toml`, fuera del alcance del spike); `xarray` está pero sin backend zarr no lee el store. Por tanto `python -m mal_data_climate.ml.olmoearth_spike --demo` intenta la lectura real, imprime el motivo literal (`RuntimeError: lectura real imposible: backend Zarr ausente ...`), hace probe de conectividad (sin URL configurada no inventa petición) y ejecuta el pipeline completo sobre el **store sintético etiquetado** — nunca finge una lectura real.

Para la lectura real haría falta: instalar `zarr` (o `obstore`) y configurar la URL del store de Source Cooperative para la zona UTM/año del AOI.

## Limitaciones

- La evidencia de esta corrida es sintética: el R² comparado no es evidencia de utilidad real; el veredicto para adopción queda NO-GO hasta repetir con tile real.
- El pooling recorta el borde sobrante del tile (no llega a celda completa).
- El coste del baseline se cuenta como los bytes del raster DEM del que salen sus features; comparaciones futuras deberían contar también la descarga/preproceso real de ese raster.
- Memoria pico aproximada por suma de arrays vivos, no medida con `tracemalloc`/RSS.
