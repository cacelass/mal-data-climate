# reviewer · DATA-010

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.75

## Criterios (rúbrica R-1..R-6)
R-1: cumplido SOLO como spike de pipeline sintetico etiquetado; NO cumplido como lectura real — pytest 13 passed; demo: LECTURA REAL NO disponible (zarr/obstore ausentes), fallback store SINTETICO etiquetado, emb_r2=0.931 base_r2=0.644 emb_bytes=5760000 base_bytes=1440000 coste x4.00, verdict NO-GO. Criterio 1 literal (embeddings OLMoEarth reales del AOI Kumasi y comparacion real) NO queda satisfecho: fetch_real_tile no ejercitado contra Source Cooperative. La aprobacion es exclusivamente al alcance de pipeline comunicado por el lider (injectable fetch, dequant, mascara -128, pooling, baseline propio, medicion y gate), nunca fingiendo lectura real.
R-2: cumplido — tests/test_olmoearth_spike.py (13) cubre dequant exacta (|q|/127.5)^2*sign, mascara -128/NaN y fraccion, validate_tile, pooling media/std y celda todo-nodata, veredicto GO/NO-GO, fetch inyectado contando bytes y demo fallback etiquetado; revertir formula o guarda synthetic rompe tests.
R-3: cumplido — codigo en mal_data_climate/ml/olmoearth_spike.py, sin dependencias nuevas ni tocar pyproject, sin escrituras fuera del modulo del spike.
R-4: cumplido (acotado) — git status de los 3 ficheros DATA-010: solo esos 3 untracked nuevos; ignorado el resto de features en paralelo segun instruccion.
R-5: cumplido — sin jerarquia de interfaces; FetchFn es un Callable minimo como seam inyectable/testeable, con implementacion real declarada y fake solo en tests.
R-6: cumplido (acotado) — grep en los 3 ficheros sin /home/, secretos, tokens ni claves; sin rutas absolutas.

## Criterios de aceptacion DATA-010 (lectura explicita)
1. Spike AOI: NO literal / SI como pipeline — AOI Kumasi definido y pipeline completo ejercido sobre sintetico etiquetado; ninguna lectura real de Source Cooperative.
2. Medicion: bytes emb vs DEM baseline contados, memoria pico aproximada por nbytes (demo peak_bytes~28812800) y latencia de pooling/demo medidas; limitaciones documentadas (base_latency=0.0 en run_spike, pico aproximado no tracemalloc/RSS).
3. NO-GO explicito: SI satisfecho por el NO-GO honesto en codigo — decide_verdict solo permite GO con fuente real y (bate ΔR2>0.02 o empata con coste <= baseline); con source=synthetic siempre NO-GO, incluso con emb R2 0.931 > base 0.644 a coste x4.00. No autoriza adopcion.
4. No sustituye: SI — doc references/14 y docstring: lluvia/temperatura (anual pooled, sin unidades ni timing intra-anual, sin forzamiento), DEM 30m y agua efimera sub-10m; licencia OlmoEarth/Ai2 con atribucion documentada.

## Evidencia ejecutada (acotada, sin gate ni suite completa por instruccion)
- OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 uv run pytest tests/test_olmoearth_spike.py -q -> 13 passed in 5.40s (modulo 90% cov)
- uv run ruff check mal_data_climate/ml/olmoearth_spike.py tests/test_olmoearth_spike.py -> All checks passed!
- uv run mypy --strict mal_data_climate/ml/olmoearth_spike.py -> Success: no issues found in 1 source file
- python -m mal_data_climate.ml.olmoearth_spike --demo -> LECTURA REAL NO disponible RuntimeError backend Zarr ausente [zarr, obstore]; probe sin URL; sintetico emb_r2=0.931 base_r2=0.644 emb_bytes=5760000 base_bytes=1440000 peak~28812800 latency=0.34s; verdict=NO-GO | fuente='synthetic' ... | embedding bate ΔR2=0.286 coste x4.00

## Bloqueantes
Ninguno para el alcance aprobado (spike de pipeline sintetico con NO-GO). Para adopcion real sigue bloqueante, ya cubierto por el NO-GO: instalar zarr/obstore, configurar URL real, ejercitar fetch_real_tile contra el store y repetir comparacion con etiqueta real.

## No bloqueante
fetch_real_tile ignora bbox/recorte y su rama de backend queda sin ejercitar (lineas zarr sin cobertura); N_DIMS_REAL=64 definido pero no aplicado al pooled; valid_fraction usa dim0 como proxy; baseline_features duplica std como rugosidad; latencia baseline 0.0 y pico de memoria aproximado. Todo ello no invalida el spike de pipeline ni el NO-GO, pero impide cualquier GO futuro sin trabajo adicional.
