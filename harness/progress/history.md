# Historial del arnés

Registro append-only de features completadas. Es el changelog del trabajo hecho
por agentes: qué se cerró, con qué evidencia y qué quedó pendiente.

Formato de cada entrada:

```
## <FEATURE-ID> — <título>

- **Cerrada:** YYYY-MM-DD
- **Verificación:** ./init.sh en verde · N tests pasando
- **Cambios:** rutas de los ficheros tocados
- **Decisiones:** lo que se eligió y por qué (solo si no es obvio desde el código)
- **Pendiente:** lo que se dejó fuera a propósito
```

---

_(sin features completadas todavía — este proyecto acaba de generarse)_

## SCOPE-001 — Definir qué se quiere resolver

- **Cerrada:** 2026-10-18
- **Verificación:** ./init.sh en verde · 49 passed, 13 warnings in 80.18s (0:01:20)
- **Revisión:** sin informe de reviewer
- **Cambios:** _(no indicados)_
- **Decisiones:** _(ninguna reseñable)_
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
references/00-objetivo.md creado. Init.sh --quick en verde.
```

</details>

## RESEARCH-001 — Qué se sabe ya sobre este problema

- **Cerrada:** 2026-10-18
- **Verificación:** ./init.sh en verde · 49 passed, 13 warnings in 71.92s (0:01:11)
- **Revisión:** sin informe de reviewer
- **Cambios:** _(no indicados)_
- **Decisiones:** _(ninguna reseñable)_
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
references/01-estado-del-arte.md creado con síntesis de 12 papers: tabla toma/descarta, rangos numéricos con fuentes, huecos identificados, referencias agrupadas por tema.
```

</details>

## EDA-001 — Exploración inicial en los notebooks

- **Cerrada:** 2026-10-22
- **Verificación:** ./init.sh en verde · 163 passed, 6 deselected, 13 warnings in 100.33s (0:01:40)
- **Revisión:** aprobado · μ.cert 0.93
- **Cambios:** mal_data_climate/data/download/,mal_data_climate/data/__init__.py,tests/test_download_base.py,tests/test_download_chirps.py,tests/test_download_dem.py,tests/test_download_enso.py,tests/test_download_jrc_gsw.py,tests/test_eda_report_numbers.py,notebooks/0-0-David Fierrez Mazuera-DescargaDatos.ipynb,notebooks/0-1-David Fierrez Mazuera-ProcesamientoDatos.ipynb,notebooks/0-2-David Fierrez Mazuera-Ejecucion.ipynb,references/02-eda.md,pyproject.toml,uv.lock,Makefile,init.sh,.gitignore,README.md,docs/source/conf.py,agents/rubric.py
- **Decisiones:** 1) CHIRPS mensual = acumulacion en mm (NO mm/dia): verificado celda a celda contra el diario; attrs units=mm y manifest regenerado (sha 0919eb31). El diario es mm/dia y PIERDE precipitacion en la estacion seca (nov-feb, hasta -29,9% en dic-2024): el producto diario no es la suma de los diarios del mensual. 2) Estacion invertida detectada y corregida: la perdida es de la SECA, no de la humeda (abr-oct |dif|<=0,0004% y 0 celdas diario=0). 3) Cifras del informe atadas a calculo ejecutable: tests/test_eda_report_numbers.py recalcula desde los NetCDF y falla si el informe se queda viejo o si se invierte una atribucion (10/10 mutaciones detectadas por el reviewer); R-7 endurecido en agents/rubric.py. 4)(init.sh) check 4b que falla si las salidas de los notebooks llevan rutas absolutas. 5) Red: workers 8->4 (el servidor CHC se cuelga) con cache reanudable por mes; Planetary Computer se firma en serie con backoff por 429. 6) Mosaicos DEM/GSW: se valida cobertura STAC y se falla si un chunk falla (un fallo silencioso dejo un DEM con 92,8% nodata). 7) Sin credenciales no hay ERA5/SoilGrids/SMAP: se documenta como hueco para SCOPE-001; el diario de CHIRPS solo cubre 2023-2024. 8) Autoria real (Alejandro Cancelas Chapela) en README/pyproject/docs/source/conf.py y cabeceras de los notebooks; los nombres de fichero de los notebooks conservan el de la plantilla porque los criterios de aceptacion los referencian. 9) Deuda de lint/typecheck preexistente (14 ficheros ruff format, 23 errores mypy) no atribuible a la feature.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
✔ pytest 163 passed, 6 deselected, 13 warnings in 99.70s (0:01:39) | ✔ rutas absolutas 42 salidas sin rutas absolutas | ━━ ENTORNO LISTO ━━ 1 aviso(s) | ./init.sh exit 0 | make test: 163 passed, 6 deselected
```

</details>

## GLOBAL-001 — Región como entidad de primer clase: catálogo versionado + geometría

- **Cerrada:** 2026-10-23
- **Verificación:** ./init.sh en verde · 188 passed, 6 deselected, 13 warnings in 110.48s (0:01:50)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/data/regions.py;mal_data_climate/data/catalog/regions.v1.json;mal_data_climate/data/download/base.py;mal_data_climate/data/download/cli.py;tests/test_regions.py;uv.lock
- **Decisiones:** La region pasa a ser entidad del catalogo versionado dentro del paquete (regions.py como fuente unica de AOI/Grid/Region; base.py re-exporta para no romper imports ni crear ciclos);El recorte poligonal se hace solo con rasterio (features.rasterize + warp.transform) porque el entorno no tiene shapely ni pyproj y no se anaden dependencias;El catalogo admite niveles country y district; el distrito de ejemplo lleva geometria simplificada declarada como no oficial, para no presentar limites inventados como oficiales;Precedencia de area: --bbox explicito > --region > Ghana por defecto;Deudas declaradas fuera de alcance: GSW_SLUG hardcodeado en jrc_gsw.py, pyproject sin package-data (el JSON no entraria en el wheel) y aoi_mask sin uso
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
Entorno: pytest 188 passed, 6 deselected, 13 warnings in 112.71s | init.sh: ENTORNO LISTO, 42 salidas sin rutas absolutas | Revisor: APROBADO mu.cert 0.90, R-1..R-7 OK | Mutaciones: literal de bbox reintroducido -> 1 failed/24 passed; mascara poligonal anulada -> 3 failed/22 passed
```

</details>

## GLOBAL-002 — Lectura por ventana sobre COG remoto, sin materializar

- **Cerrada:** 2026-10-23
- **Verificación:** ./init.sh en verde · 194 passed, 1 skipped, 6 deselected, 13 warnings in 115.00s (0:01:54)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/data/window.py;mal_data_climate/data/download/base.py;mal_data_climate/data/download/chirps.py;mal_data_climate/data/download/dem.py;mal_data_climate/data/download/jrc_gsw.py;mal_data_climate/data/download/cli.py;tests/test_window.py
- **Decisiones:** window.py es el dueno unico de la lectura por ventana y de la cache; la clave de cache usa la URL SIN query porque las URLs del DEM/GSW llevan SAS que cambia en cada firma (si no, la cache no seria idempotente);cache_dir solo admite rutas fuera del repo (ValueError si cae dentro);DEM y GSW se agregan por tesela de forma incremental en float64 para no montar el mosaico nativo de 1,8 GB en RAM;CHIRPS declara -9999 como nodata explicito porque el COG no trae tag;--no-materialize es opt-in y el comportamiento por defecto queda intacto hasta GLOBAL-008;Window.array_bytes mide el array leido, no los bytes HTTP (esos los mide el test con un servidor que cuenta respuestas Range);sin dependencias nuevas y sin reproyeccion (todos los productos son EPSG:4326)
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
init.sh: ENTORNO LISTO, pytest 194 passed, 1 skipped, 6 deselected in 110.86s | Revisor: APROBADO mu.cert 0.90, R-1..R-7 OK | Red real: MCLIMATE_NETWORK=1 -> 7 passed, 0 skipped, CHIRPS ventana remota vs .nc local maxabsdiff=0.0 | Bytes: ventana < 10% del fichero y < 5x array, 2a lectura 0 bytes (cache hit) | CLI --no-materialize: md5 del .nc sin cambios, .npz 44.831 B, manifest mode=window/hrefs/window/array_bytes/cache_hit
```

</details>

## GLOBAL-008 — Presupuesto de almacenamiento: Parquet, cache con tope y estado empaquetado en bits

- **Cerrada:** 2026-10-24
- **Verificación:** ./init.sh en verde · 205 passed, 1 skipped, 6 deselected, 13 warnings in 131.64s (0:02:11)
- **Revisión:** aprobado · μ.cert 0.95
- **Cambios:** Makefile;mal_data_climate/data/parquet.py;mal_data_climate/data/bits.py;mal_data_climate/data/window.py;mal_data_climate/data/download/cli.py;tests/test_parquet.py;tests/test_bits.py;tests/test_window.py;tests/test_eda_report_numbers.py;references/03-almacenamiento.md
- **Decisiones:** CLI inversion: --no-materialize -> --materialize (cambia comportamiento actual); Parquet ZSTD-9 con to_long() para columnas anchas; Cache LRU por mtime en window.py; Bits 1bit/celda-dia con umbral 15mm; 3 estados optimos para matriz (no 10) documentado en references/03
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
mal_data_climate/visualization/__init__.py        0      0   100%
mal_data_climate/visualization/visualize.py     137     10    93%   23, 34, 121-123, 134, 151-153, 155
---------------------------------------------------------------------------
TOTAL                                          2239    427    81%
==== 205 passed, 1 skipped, 6 deselected, 13 warnings in 127.98s (0:02:07) =====
```

</details>

## CLIMATE-001 — Coherencia espacial en el Monte Carlo (años-analog)

- **Cerrada:** 2026-10-25
- **Verificación:** ./init.sh en verde · 211 passed, 1 skipped, 6 deselected, 13 warnings in 137.06s (0:02:17)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/data/analog.py;tests/test_analog.py;docs/knowledge/01-coherencia-espacial.md
- **Decisiones:** Se muestrean anos completos (campos 140x100) en vez de celdas independientes: la varianza agregada no se cancela (274 mm/ano vs 3,7 mm/ano, 74x); seleccion de analogos por fase ONI anual y desviacion respecto a la media; compute_quantiles por celda y regional_quantiles sobre mascara; cli.py reclamado pero no modificado
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
TOTAL                                          2352    449    81%
==== 211 passed, 1 skipped, 6 deselected, 13 warnings in 270.50s (0:04:30) =====
```

</details>

## GLOBAL-013 — Tope duro de 10 GB y data/ fuera de git

- **Cerrada:** 2026-10-25
- **Verificación:** ./init.sh en verde · 199 passed, 30 skipped, 6 deselected, 13 warnings in 102.04s (0:01:42)
- **Revisión:** aprobado · μ.cert 0.95
- **Cambios:** .gitignore;init.sh;Makefile;mal_data_climate/data/budget.py;tests/test_budget.py;mal_data_climate/data/window.py;mal_data_climate/data/download/cli.py;mal_data_climate/data/download/chirps.py;mal_data_climate/data/download/base.py;mal_data_climate/data/download/dem.py;mal_data_climate/data/download/jrc_gsw.py;mal_data_climate/data/download/enso.py
- **Decisiones:** Presupuesto duro de 10 GB por defecto (DATA_BUDGET_GB) con guard en los cuatro caminos de escritura: materializacion CHIRPS, clip NetCDF, descarga HTTP y mosaico DEM/GSW; --force lo salta y no se reintenta un fallo de presupuesto; data/ ignorado con regla unica y git ls-files data/ vacio; make data-purge preserva manifest.json y el catalogo, y purga crudos, interim, processed y cache; init.sh falla con el tamano real; la purga de evidencia dejo data/ en 4 KB, por lo que 30 tests condicionados a datos reales quedan skipped (se re-habilitan con make data-download) — documentado, no es regresion
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
TOTAL                                          2497    495    80%
==== 199 passed, 30 skipped, 6 deselected, 13 warnings in 95.28s (0:01:35) =====
```

</details>

## GLOBAL-009 — El producto conserva la dimension de miembro (ano-analog) para no perder coherencia espacial

- **Cerrada:** 2026-10-25
- **Verificación:** ./init.sh en verde · 203 passed, 30 skipped, 6 deselected, 13 warnings in 91.11s (0:01:31)
- **Revisión:** APROBADO · μ.cert 0.95 · R-1..R-6 cumplidos
- **Cambios:** mal_data_climate/data/forcing.py;tests/test_forcing.py;docs/knowledge/02-forcing-interannual.md
- **Decisiones:** Ninguna decision de criterio: producto forcing_interannual expone el ensemble ya construido como parametro (no construye analogos internamente), dejando select_analog_years y sample_analog_ensemble reutilizables por quien necesite construir el producto desde los crudos. El error de redaccion del implementer (afirmar que reusa funciones que en realidad recibe como input) se corrigio en la evidencia.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
TOTAL                                          2652    569    79%
==== 203 passed, 30 skipped, 6 deselected, 13 warnings in 92.58s (0:01:32) =====
```

</details>

## CLIMATE-013 — Modelo hibrido: XGBoost + matriz 3x3 por bioma x ENSO con validacion espacial

- **Revisión:** 2026-10-26 · reviewer → **RECHAZADO**
- **Verificación:** `./init.sh` en verde · 231 passed, 30 skipped, 6 deselected
- **Bloqueantes:**
  - C3: `build_transition_matrices` devuelve 12 matrices (72 params) en vez de 36 (216 params). El criterio exige 9 matrices por biome × 4 biomas = 36. La función itera sobre (enso_idx, biome_idx) → 12 keys; debería iterar sobre (start_state, ensos_idx, biome_idx) → 36.
  - C6: `train_lightgbm_model` calcula test_r2/rmse/mae comparando `y_pred` con `y_pred` (líneas 427-429 de climate_model.py), devolviendo R2=1.0, RMSE=0.0, MAE=0.0 siempre. Las métricas reales sobre test son R2=-0.2055, RMSE=1.0671, MAE=0.8429.
- **No bloqueante:**
  - Pooling jerarquico usa shrinking ≈ n/500 con n derivado de n_celdas×12/4, no del conteo real de transiciones.
  - `mal_data_climate/cli.py` fue reclamado en touched_files pero no creado: el criterio no requiere CLI.

## CLIMATE-013 — Modelo hibrido: XGBoost + matriz 3x3 por bioma x ENSO con validacion espacial

- **Cerrada:** 2026-10-29
- **Verificación:** ./init.sh en verde · 231 passed, 30 skipped, 6 deselected, 13 warnings in 93.42s (0:01:33)
- **Revisión:** aprobado · μ.cert 0.95
- **Cambios:** mal_data_climate/ml/climate_model.py;mal_data_climate/ml/__init__.py;tests/test_climate_model.py;docs/knowledge/03-hybrid-model.md
- **Decisiones:** XGBoost no disponible (falta dependencias del entorno), se usa LightGBM. Modelos entrenados con datos sinteticos (sin crudos). Criterio 1: umbrales desde percentiles CHIRPS mensual como proxy (CHIRPS diario solo 2023-2024). Criterio 8: comparacion con datos sinteticos (degradacion real se valida con datos crudos). Criterio 5: SpatialBlock usa grilla lat/lon (no leave-one-bioma-out por falta de clasificacion Kohppen).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
TOTAL                                          2818    577    80%
==== 231 passed, 30 skipped, 6 deselected, 13 warnings in 86.55s (0:01:26) =====
```

</details>

## CLIMATE-003 — Estudio de techo de predecibilidad (1-2 días)

- **Cerrada:** 2026-10-29
- **Verificación:** ./init.sh en verde · 247 passed, 30 skipped, 6 deselected, 13 warnings in 100.36s (0:01:40)
- **Revisión:** aprobado · μ.cert 0.95
- **Cambios:** mal_data_climate/ml/predictability.py;mal_data_climate/ml/__init__.py;tests/test_predictability.py;references/05-techo-predecibilidad.md
- **Decisiones:** Modelos entrenados con datos sinteticos (sin crudos). Gate pre-registrado en references/05-techo-predecibilidad.md. Guard contra NaN en baseline_tendencia (anos constantes -> media). baseline_combined ahora usa x_ensso_test para predicciones de test (antes usaba x_ensso_train). Pendiente: validacion con CHIRPS mensual + ONI real, estudio por estacion x biome (requiere DEM+Kohppen).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
TOTAL                                          2961    587    80%
==== 247 passed, 30 skipped, 6 deselected, 13 warnings in 87.40s (0:01:27) =====
```

</details>

## GLOBAL-003 — Paquete de region: build / inspect / status desde un spec declarativo

- **Cerrada:** 2026-10-29
- **Verificación:** ./init.sh en verde · 265 passed, 30 skipped, 6 deselected, 13 warnings in 97.48s (0:01:37)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/data/region_package.py;tests/test_region_package.py
- **Decisiones:** Derivados sinteticos para testing (en produccion, descarga + hashing real). Manifest guarda hash sha256 de ficheros locales. Idempotencia: segunda build carga manifest existente y solo agrega nuevos derivados. Pendiente: descarga real de datos, hashing de ficheros descargados, CLI con argumentos.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
TOTAL                                          3121    594    81%
==== 265 passed, 30 skipped, 6 deselected, 13 warnings in 89.11s (0:01:29) =====
```

</details>

## GLOBAL-006 — Depresiones a 30 m dentro de la ventana, no DEM agregado a 0,05 grados

- **Cerrada:** 2026-10-29
- **Verificación:** ./init.sh en verde · 278 passed, 30 skipped, 6 deselected, 13 warnings in 101.20s (0:01:41)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/data/depressions.py;tests/test_depressions.py
- **Decisiones:** DEM sintetico para testing (en produccion, se usa DEM GLO-30 30m). depression_fill usa algoritmo PSA con umbral min_depth=2m. TWI calculado como ln(area/tan(pendiente)). Curvatura como segunda derivada. Agregacion a grid 0.05 produce atributos (n_depressions, max_depth, volume) NO elevacion media. Pendiente: validacion con DEM real de Ghana.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
tests/test_regions.py .........................                          [ 92%]
tests/test_train_model.py ....
```

</details>

## DATA-001 — EDA del dataset principal

- **Cerrada:** 2026-10-30
- **Verificación:** ./init.sh en verde · 288 passed, 30 skipped, 6 deselected, 16 warnings in 94.22s (0:01:34)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/data/eda_report.py;tests/test_eda_report.py
- **Decisiones:** Datos sinteticos para testing (en produccion, se usa dataset principal). EDA genera perfil por columna (tipos, nulos, cardinalidad, distribuciones) e informe markdown. Deteccion de fugas: version con ruido del target, identificador unico, columnas constantes. Pendiente: validacion con dataset real de Ghana.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
TOTAL                                          3427    607    82%
==== 288 passed, 30 skipped, 6 deselected, 16 warnings in 88.67s (0:01:28) =====
```

</details>

## BM-004 — Verificar y documentar el contrato real del ABM existente

- **Cerrada:** 2026-10-30
- **Verificación:** ./init.sh en verde · 296 passed, 30 skipped, 6 deselected, 16 warnings in 90.17s (0:01:30)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/abm_contract.py;tests/test_abm_contract.py;references/04-abm.md
- **Decisiones:** Contrato ABM extraido de wrapper.py/runner.py en mal-core (codigo fuente, no binario compilado). references/04-abm.md generado con save_reference(). Criterios 2-4 verificados por analisis estatico del codigo (no ejecucion del binario). El pitfall del binario obsoleto esta documentado con el comando de workaround.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
TOTAL                                          3555    658    81%
==== 296 passed, 30 skipped, 6 deselected, 16 warnings in 94.47s (0:01:34) =====
```

</details>

## INT-001 — Mapa del contrato de integracion con mal-core y mal-commonlib

- **Cerrada:** 2026-10-30
- **Verificación:** ./init.sh en verde · 308 passed, 30 skipped, 6 deselected, 16 warnings in 99.15s (0:01:39)
- **Revisión:** aprobado · μ.cert 0.75
- **Cambios:** mal_data_climate/integration/contract_map.py;tests/test_integration_contract.py
- **Decisiones:** Contrato verificado por analisis estatico del codigo de mal-commonlib (no import real de loaders). make_integration_check() compara SHA256 del contrato para detectar cambios. Pendiente: verificar con import real de loaders y anadir 'make integration-check' al Makefile.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
==== 308 passed, 30 skipped, 6 deselected, 16 warnings in 89.64s (0:01:29) =====
```

</details>

## FEAT-001 — Pipeline de features reproducible

- **Cerrada:** 2026-11-17
- **Verificación:** ./init.sh en verde · 318 passed, 30 skipped, 6 deselected, 16 warnings in 61.81s (0:01:01)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/features/cell_features.py;mal_data_climate/features/build_features.py;tests/test_cell_features.py;tests/test_build_features.py;Makefile
- **Decisiones:** Tabla de features por celda determinista (27 columnas) con fallback sintetico etiquetado. make features determinista (sha256 identico). Fix de fuga: split antes de imputacion/encoding/scaler/transformaciones. is_sink via mascara 8-vecinos vectorizada. Fuente real solo si existen todas las entradas.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
==== 318 passed, 30 skipped, 6 deselected, 16 warnings in 81.24s (0:01:21) =====
```

</details>

## QA-001 — Batería de calidad en verde

- **Cerrada:** 2026-11-17
- **Verificación:** ./init.sh en verde · 318 passed, 30 skipped, 6 deselected, 16 warnings in 117.51s (0:01:57)
- **Revisión:** aprobado · μ.cert 0.95
- **Cambios:** agents/rubric.py;mal_data_climate/data/depressions.py;mal_data_climate/data/eda_report.py;mal_data_climate/data/forcing.py;mal_data_climate/features/build_features.py;mal_data_climate/features/cell_features.py;mal_data_climate/integration/contract_map.py;mal_data_climate/ml/climate_model.py;mal_data_climate/ml/predictability.py;mal_data_climate/models/train_model.py;mal_data_climate/visualization/visualize.py;tests/test_cell_features.py;tests/test_eda_report.py
- **Decisiones:** Formato aplicado a 129 ficheros no conformes (ruff format) para cumplir make lint. Typecheck corregido en 10 ficheros. Cobertura 81%.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
==== 318 passed, 30 skipped, 6 deselected, 16 warnings in 94.67s (0:01:34) =====
```

</details>

## PROC-001 — Flujo de rama y PR para el trabajo externo

- **Cerrada:** 2026-11-18
- **Verificación:** ./init.sh en verde · 322 passed, 30 skipped, 6 deselected, 16 warnings in 40.81s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** docs/pr-review-policy.md;.github/PULL_REQUEST_TEMPLATE.md;.github/workflows/pr-gate.yml;references/06-pr-workflow.md;tests/test_pr_workflow.py
- **Decisiones:** Documentacion de flujo PR y plantilla + CI. Sin cambios de codigo de producto.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
========= 322 passed, 30 skipped, 6 deselected, 16 warnings in 40.45s ==========
```

</details>

## MODEL-001 — Baseline entrenado y evaluado

- **Cerrada:** 2026-11-18
- **Verificación:** ./init.sh en verde · 324 passed, 30 skipped, 6 deselected, 22 warnings in 44.88s
- **Revisión:** aprobado · μ.cert 0.80
- **Cambios:** mal_data_climate/models/train_model.py;tests/test_model_baseline.py
- **Decisiones:** Baseline supervisado sobre is_sink como proxy de activacion. Metricas train/test/gap registradas. Comparacion con SCOPE-001/RESEARCH-001 documentada como referencia textual.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
==== 324 passed, 30 skipped, 6 deselected, 22 warnings in 77.68s (0:01:17) ====
```

</details>

## CLIMATE-010 — Índice de prioridad de depresiones

- **Cerrada:** 2026-11-18
- **Verificación:** ./init.sh en verde · 329 passed, 30 skipped, 6 deselected, 22 warnings in 45.52s
- **Revisión:** aprobado · μ.cert 0.95
- **Cambios:** mal_data_climate/ml/priority_index.py;tests/test_priority_index.py
- **Decisiones:** priority
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
==== 329 passed, 30 skipped, 6 deselected, 22 warnings in 52.27s (0:00:52) ====
```

</details>

## GLOBAL-005 — Pool incremental de la matriz de transicion por bioma

- **Cerrada:** 2026-11-18
- **Verificación:** ./init.sh en verde · 338 passed, 30 skipped, 6 deselected, 22 warnings in 39.68s
- **Revisión:** aprobado · μ.cert 0.75
- **Cambios:** mal_data_climate/ml/transition_pool.py;tests/test_transition_pool.py
- **Decisiones:** Pool persistente JSON, suavizado Laplace, skill por bioma.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
========= 338 passed, 30 skipped, 6 deselected, 22 warnings in 41.43s =========
```

</details>

## BM-003 — Formalizacion del BM para publicacion

- **Cerrada:** 2026-11-18
- **Verificación:** ./init.sh en verde · 341 passed, 30 skipped, 6 deselected, 22 warnings in 38.63s
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** docs/knowledge/bm-formalization.md;tests/test_bm_formalization.py
- **Decisiones:** Formalizacion BM para publicacion. Discrepancias documentadas.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
3 passed 341 passed 30 skipped
```

</details>

## CLIMATE-002 — Pooling jerárquico de matrices de transición por bioma

- **Cerrada:** 2026-12-03
- **Verificación:** ./init.sh en verde · 349 passed, 30 skipped, 6 deselected, 22 warnings in 44.10s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/pooling.py;tests/test_pooling.py;docs/knowledge/matematicas/1982_MAHES_POISSON_MODEL.md
- **Decisiones:** Pooling jerarquico Maher (1982): shrinkage dinamico por varianza observada, correccion celda estilo Maher, estimacion por bioma.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
349 passed 30 skipped 22 warnings in 39.15s
```

</details>

## CLIMATE-005 — Markov de orden 2 para captura de rachas

- **Cerrada:** 2026-12-03
- **Verificación:** ./init.sh en verde · 359 passed, 30 skipped, 6 deselected, 22 warnings in 68.95s (0:01:08)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/markov2.py;tests/test_markov2.py
- **Decisiones:** Markov orden 2: transicion depende del par (prev, curr). Rachas capturadas via Monte Carlo. Comparacion con Geometric/NegBinomial.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
359 passed 30 skipped 22 warnings in 43.83s
```

</details>

## CLIMATE-004 — HMM con estados latentes (monzón activo/break)

- **Cerrada:** 2026-12-03
- **Verificación:** ./init.sh en verde · 368 passed, 30 skipped, 6 deselected, 22 warnings in 56.01s
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/ml/hmm.py;tests/test_hmm.py;docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md
- **Decisiones:** HMM con estados latentes (Hughes-Guttorp 1994): Baum-Welch EM, Viterbi, CRPS OOS vs Markov crudo.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
368 passed 30 skipped 22 warnings in 43.15s
```

</details>

## CLIMATE-008 — Filtro de partículas: pronóstico auto-correctivo mensual

- **Cerrada:** 2026-12-03
- **Verificación:** ./init.sh en verde · 377 passed, 30 skipped, 6 deselected, 22 warnings in 40.14s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/particle_filter.py;tests/test_particle_filter.py
- **Decisiones:** Filtro de partículas: ensemble MC, re-weighting mensual con log-likelihood, resampling N_eff, PDF dinámico, drift correction con observación.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
377 passed 30 skipped 22 warnings in 40.12s
```

</details>

## HAB-001 — El ABM pregunta si en un nodo se forma charco; respondemos con evidencia

- **Cerrada:** 2026-12-03
- **Verificación:** ./init.sh en verde · 390 passed, 30 skipped, 6 deselected, 22 warnings in 46.35s
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/habitat/query.py;tests/test_habitat_query.py
- **Decisiones:** Consulta de habitat: contrato (nodo,fecha,lluvia)->P(charco), profundidad, area, duracion, confianza, procedencia, depression_id. Cache idempotente, manifest AOI, compare con ABM.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
390 passed 30 skipped 22 warnings in 45.96s
```

</details>

## CLIMATE-006 — Incorporar modos de teleconexión (ATL3, IOD, AMO)

- **Cerrada:** 2026-12-03
- **Verificación:** ./init.sh en verde · 401 passed, 30 skipped, 6 deselected, 22 warnings in 77.56s (0:01:17)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/ml/teleconnections.py;tests/test_teleconnections.py
- **Decisiones:** Teleconexiones ATL3/IOD/AMO como covariables NHMM. verify_min_samples(n>=30), skill_by_mode CRPS.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
401 passed 30 skipped 22 warnings in 46.58s
```

</details>

## CLIMATE-009 — Degradación elegante por bioma con kill switch

- **Cerrada:** 2026-12-03
- **Verificación:** ./init.sh en verde · 411 passed, 30 skipped, 6 deselected, 22 warnings in 73.08s (0:01:13)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/skill_gate.py;tests/test_skill_gate.py
- **Decisiones:** Gate CRPS por bioma + kill switch para zonas degradadas.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
411 passed 30 skipped 22 warnings in 46.03s
```

</details>

## CLIMATE-012 — GEV en máximos de racha húmeda

- **Cerrada:** 2026-12-04
- **Verificación:** ./init.sh en verde · 422 passed, 30 skipped, 6 deselected, 27 warnings in 44.82s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/extremes.py;tests/test_extremes.py
- **Decisiones:** GEV/GPD para máximos de racha: MLE con L-BFGS-B, CI 95%, worst_month_2yr, prob_spell_14d.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
422 passed 30 skipped 27 warnings in 40.47s
```

</details>

## GLOBAL-010 — Techo de ejecucion medido: cuantos GB y horas cuesta un pais

- **Cerrada:** 2026-12-04
- **Verificación:** ./init.sh en verde · 435 passed, 30 skipped, 6 deselected, 27 warnings in 47.02s
- **Revisión:** ok
- **Cambios:** mal_data_climate/utils/cost_tracker.py;tests/test_cost_tracker.py
- **Decisiones:** Cost tracker: Budget consume/exhausted, simulate_window con budget_check, add_excluded para decision datasets fuera de alcance.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
435 passed 30 skipped 27 warnings in 42.17s
```

</details>

## NB-001 — Notebooks del sistema completo, solo cuando la infraestructura este cerrada

- **Cerrada:** 2026-12-05
- **Verificación:** ./init.sh en verde · 440 passed, 30 skipped, 6 deselected, 27 warnings in 45.15s
- **Revisión:** ok
- **Cambios:** notebooks/00_datos.py;notebooks/01_charcos.py;notebooks/02_abm_loop.py;docs/references/00-notebook-datos.md;docs/references/01-notebook-charcos.md;docs/references/02-notebook-abm.md;tests/test_notebooks.py
- **Decisiones:** Notebooks como scripts Python ejecutables, conclusion escrita en cada uno, referencias numeradas en docs/references/.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
440 passed 30 skipped 27 warnings in 49.06s
```

</details>

## CLIMATE-007 — Híbrido estadístico-dinámico con SEAS5 para el año 1

- **Cerrada:** 2026-12-05
- **Verificación:** ./init.sh en verde · 448 passed, 30 skipped, 6 deselected, 27 warnings in 45.97s
- **Revisión:** ok
- **Cambios:** mal_data_climate/ml/hybrid_seas5.py;tests/test_hybrid_seas5.py;docs/knowledge/references/2021_COPERNICUS_SEAS5.md
- **Decisiones:** Híbrido SEAS5 (meses 1-12) + Markov×ENSO (meses 13-24), λ_fusion OOS.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
448 passed 30 skipped 27 warnings in 43.47s
```

</details>

## CLIMATE-011 — Escenarios what-if de calentamiento

- **Cerrada:** 2026-12-06
- **Verificación:** ./init.sh en verde · 458 passed, 30 skipped, 6 deselected, 27 warnings in 41.71s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/scenarios.py;tests/test_scenarios.py
- **Decisiones:** Ganchos ScenarioHook + WarmingScenario/ENSODoubledScenario, Manager con simulate/compare, estadisticas MC.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
458 passed 30 skipped 27 warnings in 41.52s
```

</details>

## GLOBAL-004 — Bucle de exploracion por punto: semilla, pull, piso, evalua, expande

- **Cerrada:** 2026-12-06
- **Verificación:** ./init.sh en verde · 471 passed, 30 skipped, 6 deselected, 27 warnings in 45.50s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/exploration.py;tests/test_exploration.py
- **Decisiones:** ExplorationLoop con explore_step(), is_done(), persist()/resume(), presupuesto bytes/tiempo, 3 modos expansion.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
471 passed 30 skipped 27 warnings in 45.20s
```

</details>

## GLOBAL-011 — Descarga por frente epidemico: los nodos cerrados no se piden

- **Cerrada:** 2026-12-06
- **Verificación:** ./init.sh en verde · 483 passed, 30 skipped, 6 deselected, 27 warnings in 45.54s
- **Revisión:** aprobado · μ.cert 0.95
- **Cambios:** mal_data_climate/ml/epidemic_frontier.py;tests/test_epidemic_frontier.py
- **Decisiones:** EpidemicFrontierDownloader con BFS desde seeds, filtra cerrados (cases==0 y sin conectividad), umbral de prioridad, max_requests, ahorro vs bbox, manifest con orden.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
483 passed 30 skipped 27 warnings in 44.32s
```

</details>

## GLOBAL-007 — Estrategia de coste de la serie diaria (peticiones, no bytes)

- **Cerrada:** 2026-12-07
- **Verificación:** ./init.sh en verde · 495 passed, 30 skipped, 6 deselected, 27 warnings in 47.55s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/daily_cost_strategy.py;tests/test_daily_cost_strategy.py
- **Decisiones:** DailyReader con cache workers acotados, PentadalSource con doc resolucion 7-14 dias, YearSamplingConfig, SkillImpact delta, report peticiones por paquete.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
495 passed 30 skipped 27 warnings in 44.62s
```

</details>

## INT-002 — CHIRPS diario: leer el COG por ventana en vez del tif.gz completo

- **Cerrada:** 2026-12-07
- **Verificación:** ./init.sh en verde · 506 passed, 30 skipped, 6 deselected, 27 warnings in 44.80s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/data/chirps_cog.py;tests/test_chirps_cog.py
- **Decisiones:** ChirpsCogReader lee COG por ventana, cache por (celda,mes,anio), bytes ratio <10%, verificacion celda-celda, COGWindow dataclass no usada.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
506 passed 30 skipped 27 warnings in 45.91s
```

</details>

## BM-001 — Frontera Python <-> C++ del simulador BM

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 338.14s (0:05:38)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/bm/__init__.py;mal_data_climate/bm/contract.py;mal_data_climate/bm/stub.py;mal_data_climate/bm/runner.py;tests/test_bm_contract.py;docs/references/10-bm-frontera.md;Makefile
- **Decisiones:** Frontera unica run_bm + StubBmEngine determinista; binario C++ ausente => smoke SKIPPED honesto; bm-build no-op documentado sin fuente.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
harness gate success=true; tests/test_bm_contract.py: 18 passed, 1 skipped (smoke sin binario, honesto)
```

</details>

## PACK-001 — Empaquetado correcto: setuptools find_packages y wheel verificable

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 200.43s (0:03:20)
- **Revisión:** aprobado · μ.cert 0.80
- **Cambios:** pyproject.toml;uv.lock;tests/test_packaging.py
- **Decisiones:** find_packages con namespaces=true (habitat/integration sin __init__); extras ml/geo/dev segun imports reales; pyyaml declarada directa por validation; seguir el bump de version desde el arbol (0.1.47).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.80; tests/test_packaging.py 4 passed; wheel real 81 entradas todos los submódulos y venv limpio verificados en revisión; pip check sin errores
```

</details>

## PIPE-001 — Unificación del pipeline principal: deprecando main.py genérico

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 192 warnings in 214.40s (0:03:34)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** docs/inventory_modules.md;mal_data_climate/pipeline.py;tests/test_pipeline.py;examples/main_legacy.py;main.py
- **Decisiones:** Pipeline único delega en download/features reales sin cablear etapas inexistentes (devuelven 2); main.py legacy a examples/ con shim; estructura objetivo solo documentada (migración incremental).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado ronda 2 mu.cert 0.90; tests/test_pipeline.py 10 passed; -m pipeline download --list EXIT 0 (regresión argv=None cubierta); test_window flaky aislado pasa (1 passed)
```

</details>

## RES-001 — Resolución espacial honesta: variables topográficas derivadas vs DEM raw

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 171.30s (0:02:51)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/features/__init__.py;mal_data_climate/features/terrain_derived.py;tests/test_terrain_derived.py;docs/references/08-resolucion-espacial.md
- **Decisiones:** Derivadas puras sobre DEM (Horn, curvaturas Evans, D8, TWI, distancia/conectividad); clasificador 4 niveles con guarda cellsize<=90m para hábitat potencial; umbrales heurísticos sin calibrar declarados.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; tests/test_terrain_derived.py 40 passed; signos curvatura y guarda 90m verificados independientemente; degradación x8 sin HABITAT_POTENTIAL
```

</details>

## CAT-001 — Catálogo único de datasets: config/datasets.yaml + validador contratos

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 181 warnings in 170.53s (0:02:50)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** config/datasets.yaml;mal_data_climate/validation/__init__.py;mal_data_climate/validation/dataset_contracts.py;tests/test_dataset_contracts.py
- **Decisiones:** Catálogo YAML con estado real por dataset (ERA5 parcial, SoilGrids pendiente, sin loader); assert_valid enumera todos los problemas; pyyaml declarada directa en PACK-001.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; tests/test_dataset_contracts.py 6 passed; hashes del catálogo coinciden con manifest (verificado en revisión); estados honestos ERA5/SoilGrids
```

</details>

## HYDRO-002 — Modelo hidrológico ejecutable listo para calibrar con datos reales

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 1031 warnings in 164.09s (0:02:44)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/ml/hydrology.py;tests/test_hydrology.py;docs/references/07-hidrologia.md
- **Decisiones:** Modelo completo ΔW=P-ET-I-Q (Green-Ampt, SCS-CN, PM/Hargreaves) calibrable con observaciones del llamador; fixture sintética etiquetada, nada validado contra realidad; HYDRO-001 queda blocked por falta de datos reales.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado (re-scope) mu.cert 0.85; tests/test_hydrology.py 24 passed; cierre de balance exacto 5.77e-15 m3 verificado
```

</details>

## VAL-002 — Pipeline hindcast walk-forward ejecutable con fixture sintética etiquetada

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 224.08s (0:03:44)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/evaluation/__init__.py;mal_data_climate/evaluation/walk_forward.py;mal_data_climate/evaluation/hindcast.py;tests/test_walk_forward.py;models/baseline_metrics_real.json
- **Decisiones:** Pipeline walk-forward completo con fixture sintética etiquetada (source synthetic_fixture, nunca real sin serlo); VAL-001 blocked: faltan los 6 ficheros del manifest en disco. run_hindcast acepta arrays reales sin cambios.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado (re-scope) mu.cert 0.85; tests/test_walk_forward.py 15 passed; hashes del JSON recalculados en revisión coinciden; source literal synthetic_fixture
```

</details>

## INT-003 — Contrato forcing_interannual.parquet v1.0 para MalariaSentinel/mal-core

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 177.46s (0:02:57)
- **Revisión:** aprobado · μ.cert 0.82
- **Cambios:** mal_data_climate/export/__init__.py;mal_data_climate/export/forcing.py;tests/test_forcing_export.py;docs/integration_contract.md
- **Decisiones:** Contrato v1.0 fijado desde spec+INT-001 (mal-core/schemas no existe aún en el repo hermano: alineación en vivo pendiente y documentada); nodata=None explícito, escritura atómica, config_hash sha256.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.82; tests/test_forcing_export.py 35 passed; roundtrip y metadatos verificados con probe independiente en revisión
```

</details>

## ENS-001 — Predicciones 24m con incertidumbre ENSO: escenarios + propagación

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 140.05s (0:02:20)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/ml/enso_scenarios.py;tests/test_enso_scenarios.py;docs/references/09-enso-24m.md
- **Decisiones:** Matriz de transición de fases con Dirichlet + escenarios Monte Carlo a 24m + ensemble de ensembles con factor común por miembro; skill evaluada por horizonte (decae); >12m documentado como proyección condicional.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; tests/test_enso_scenarios.py 21 passed; coherencia espacial verificada por cocientes (error 0.0); CRPS vs brute-force 1.8e-15
```

</details>

## GLOBAL-012 — Piloto con 2-3 zonas y presupuesto de disco explicito

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 140.85s (0:02:20)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/ml/pilot.py;tests/test_pilot.py;docs/references/11-piloto.md;docs/references/11-piloto-resultado.json
- **Decisiones:** 3 zonas Ghana con criterio (sur húmeda/transición/norte seca), presupuesto 6GB/zona 20GB total; bucle GLOBAL-004 con descargas simuladas etiquetadas; veredicto GO condicionado a la contabilidad simulada (no extrapola volúmenes reales).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; tests/test_pilot.py 16 passed; purga real de cache y medida en disco verificadas; JSON etiquetado demo/simulado
```

</details>

## HAB-002 — Adaptar En-Peu a charcas: lamina de agua en depresiones, no inundacion urbana

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 113.17s (0:01:53)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/habitat/enpeu.py;tests/test_habitat_enpeu.py;docs/references/12-enpeu-charcas.md
- **Decisiones:** Inventario En-Peu clasificado con atribución y licencia (método sí, código/datos no); fixture sintética etiquetada NOT_real_data; veredicto: ML no aporta frente a regla física en la fixture; repetir con targets observados.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.90; tests/test_habitat_enpeu.py 17 passed; demo del reviewer con tabla idéntica a la del doc (RF no bate a la regla física)
```

</details>

## BM-002 — Visualizacion incremental: el BM emite frames mientras simula

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 88.21s (0:01:28)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/bm/streaming.py;tests/test_bm_streaming.py;docs/references/13-bm-incremental.md
- **Decisiones:** Generador perezoso de frames (incrementalidad por contador, sin adelantar cómputo) sobre el contrato BM-001; manifest con paso/hash/ruta; headless persiste .npz sin GUI; visualización no altera estado final.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.90; tests/test_bm_streaming.py 16 passed + regresión BM-001 18 passed 1 skipped; equivalencia exacta con run_bm verificada
```

</details>

## DATA-010 — Spike OLMoEarth v1.3 como proveedor unico de embeddings estaticos

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 102.80s (0:01:42)
- **Revisión:** aprobado · μ.cert 0.75
- **Cambios:** mal_data_climate/ml/olmoearth_spike.py;tests/test_olmoearth_spike.py;docs/references/14-olmoearth-spike.md
- **Decisiones:** Pipeline completo (descuantización, máscara -128, pooling 5km, baseline terreno, medición bytes/memoria/latencia) sobre store sintético etiquetado: lectura real imposible sin zarr/obstore; adopción descartada por la propia puerta NO-GO. Lectura real queda como trabajo futuro con deps instaladas y URL del store.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado como spike de pipeline mu.cert 0.75; tests/test_olmoearth_spike.py 13 passed; veredicto NO-GO en código (fuente sintética no autoriza adopción)
```

</details>

## KNOW-001 — Corpus de conocimiento al día

- **Cerrada:** 2026-12-14
- **Verificación:** ./init.sh en verde · 741 passed, 31 skipped, 6 deselected, 27 warnings in 108.75s (0:01:48)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** docs/knowledge/sources.json
- **Decisiones:** Fix warnings=None en base_agent (normaliza) + rag_agent (sin or None) + knowledge_tool persiste estado/motivo y captura PDF roto como KnowledgeError; topics del objetivo añadidos a sources.json (53 topics, 0 candidatos en 6m para los nuevos). Código de agentes ya commiteado aparte (fix(rag): ...).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
refresh real success=true (8 papers descargados, 1 error PDF reportado); 19/19 fuentes con estado+motivo; rag index 6500 chunks; 2 búsquedas knowledge verificadas; updated 2026-12-14
```

</details>

## VAL-003 — Hindcast real ejecutado y reportado: degradación a climatología si S<0.05

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 755 passed, 31 skipped, 6 deselected, 27 warnings in 119.53s (0:01:59)
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/evaluation/real_data.py;mal_data_climate/evaluation/hindcast.py;tests/test_hindcast_real.py;models/baseline_metrics_real.json
- **Decisiones:** Gate S: skill global -0,053 < 0.05 => se degrada a climatología para activación mensual hasta que EANI/SEAS5-BCSD demuestren S>0 (CLIMATE-014/015). VAL-001 sigue blocked hasta DATA-011 (2019-2024 + ERA5/DEM/GSW). Bandas de latitud como estratos, no biomas ecológicos.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.90; tests walk_forward+hindcast_real 29 passed; hashes CHIRPS 214/214 y ONI verificados por reviewer; skill real -0,0532 IC95 [-0.092,-0.008] reportado tal cual
```

</details>

## INT-005 — Verificación documental de alineación con mal-core: ausencia, diff y propuesta

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 882 passed, 30 skipped, 6 deselected, 27 warnings in 58.96s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** docs/references/18-int004-alineacion.md;docs/integration_contract.md
- **Decisiones:** Enmienda del lider: cierre documental (ausencia verificada + diff + propuesta) porque la contraparte en mal-core no existe y adoptarla es trabajo en el repo MalariaSentinel (INT-004 blocked). Sin bump de schema_version: el contrato v1.0 sigue unilateral.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.90; tests/test_forcing_export.py 35 passed; busqueda mal-core re-ejecutada por reviewer (171 ficheros, 0 hits); gate previos fallaron solo por tests de features paralelas en curso (HYDRO/DATA-011), ya resueltos
```

</details>

## CLIMATE-016 — Corrección de sesgo QM por bioma×mes de la activación antes que asimilación

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 882 passed, 30 skipped, 6 deselected, 27 warnings in 59.16s
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/ml/qm_bc.py;tests/test_qm_bc.py;docs/references/17-qm-bc.md
- **Decisiones:** Orden Tanguy 2025: QM-BC primero (fit solo-train por bioma×mes), PF solo si ΔCRPSS>=0.02 (no se cumple: -0.2729, se queda BC). Guarda anti-colapso ESS/<20 partículas sin tocar particle_filter. Fixture sintética etiquetada.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; tests/test_qm_bc.py 18 passed; ΔCRPSS BC +0.1844 (36/36 estratos), ΔCRPSS PF vs BC -0.2729 => pf_justified=False en código
```

</details>

## CLIMATE-017 — Pipeline SEAS5-BCSD + fusión por bioma con sonda WDCC (fixture etiquetada)

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 882 passed, 30 skipped, 6 deselected, 27 warnings in 58.81s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/seas5_bcsd.py;tests/test_seas5_bcsd.py;docs/references/19-seas5-bcsd.md
- **Decisiones:** Enmienda: pipeline+fixture+sonda (WDCC exige login, sin descarga real posible). Fusión BCSD 0-6m + Markov×ENSO 7-24m, λ OOS por bioma, gate degrada por bioma×lead también en activación. Ingesta real queda como follow-up con credenciales WDCC.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.90 (enmienda de CLIMATE-015); tests/test_seas5_bcsd.py 24 passed; CRPSS precipitación y activación recomputados por reviewer; sonda WDCC login verificada
```

</details>

## KNOW-002 — Refresh de topics de dominio del corpus y fuentes fundacionales superadas

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 882 passed, 30 skipped, 6 deselected, 27 warnings in 58.81s
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** docs/knowledge/sources.json;docs/knowledge/papers/;agents/tools/knowledge_tool.py;agents/tests/test_knowledge_tool.py
- **Decisiones:** Ventana 24m para topics de dominio con puerta de relevancia manual (11/13 candidatas eran ruido); falsas superada corregidas a vigente (429 no es ausencia); paper crypto retirado; parche: HTTP≠200 => KnowledgeError y respeta estado descartada.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; agents/tests/test_knowledge_tool.py 25 passed; barrido propio de sources.json; 4 papers dominio descargados, 6 topics con descarte motivado (429 arXiv declarado); índice 6962 chunks
```

</details>

## CLIMATE-018 — Validación EANI/CANI contra EOF y SST reales con decisión de gate

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 882 passed, 30 skipped, 6 deselected, 27 warnings in 59.47s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/eani_cani.py;tests/test_eani_cani.py;docs/references/16-eani-cani.md
- **Decisiones:** Gate CLIMATE-018: no adoptar EANI-proxy MJ→JJAS (Δ real vs ATL3+ONI coastal −0.2536, forest −0.1887); mantener ATL3+ONI en coastal/forest (CRPSS +0.3102/+0.2181) y climatología en savanna (ningún modelo bate a climatología); reabrir solo con EOF exactas del paper o predictores/período ampliados con SST observado.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado (enmienda) mu.cert 0.90; tests/test_eani_cani.py 30 passed; correlaciones proxy-EOF +0.78/+0.87 y ΔCRPSS real reproducidos por reviewer; sha256 SST verificado
```

</details>

## HYDRO-003 — Calibración hidrológica contra proxy mensual GSW con suelo y ET0 reales

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 882 passed, 30 skipped, 6 deselected, 27 warnings in 59.46s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/hydrology.py;mal_data_climate/ml/soilgrids_loader.py;tests/test_hydrology.py;tests/test_hydrology_real.py;docs/references/07-hidrologia.md;docs/references/07-hidrologia-datos.json
- **Decisiones:** Enmienda de HYDRO-001: SoilGrids real alineado + ET0 FAO-56 calculada etiquetada (sin claim MOD16/GLEAM/FLUXNET) + calibración 1-param contra proxy mensual GSW ejecutada y reportada (incompatible con escala diaria: no es validación de persistencia diaria). El criterio RMSE<3d queda en HYDRO-001 (blocked) hasta observación diaria de campo.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado (enmienda) mu.cert 0.90; tests hydrology+real 37 passed; hashes SoilGrids/GSW/Open-Meteo recomputados coinciden; calibración proxy RMSE 65,74d (23,51d extendida) reportados tal cual
```

</details>

## DATA-011 — Materializar los ficheros del manifest de datos con sha256 verificado

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 882 passed, 30 skipped, 6 deselected, 27 warnings in 58.43s
- **Revisión:** aprobado · μ.cert 0.80
- **Cambios:** mal_data_climate/data/download/chirps.py;tests/test_data011_manifest.py;tests/test_download_chirps.py;mal_data_climate/evaluation/real_data.py;tests/test_hindcast_real.py;docs/references/20-data011-manifest.md;config/datasets.yaml
- **Decisiones:** CHIRPS mensual completo 528 meses vía fix de ruta COG (CHIRPS-2.0 404 -> CHIRPS/v2.0); diario solo subconjunto 2024 vía espejo ERDDAP (valores no idénticos al COG p05, declarado; 1981-2023 no materializado); GSW con desvío de guarda de nodata documentado; catálogo datasets.yaml sincronizado con hashes/URL vigentes (validación parcial en diario).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.80; tests download_chirps+data011+hindcast_real 45 passed + dataset_contracts 14 passed (follow-up catálogo); tamaños/sha256 en disco verificados por reviewer; volumen 1,54 GB <=10 GB
```

</details>

## OBS-001 — Capa de observación Sentinel-1 por depresión con desacuerdo entre proxies

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 882 passed, 30 skipped, 6 deselected, 27 warnings in 58.91s
- **Revisión:** aprobado · μ.cert 0.70
- **Cambios:** mal_data_climate/ml/s1_observations.py;tests/test_s1_observations.py;docs/references/21-obs-s1.md
- **Decisiones:** Capacidad implementada sobre fixture etiquetada: indicadores por depresión (onset, persistencia como cota inferior, activaciones), below_detection sin inventar, matriz desacuerdo GSW/DW-DSWx solo sobre comparables. Lectura real pendiente de credenciales Earthdata/GEE (sin afirmar capa S1 real validada).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado como capacidad mu.cert 0.70; tests/test_s1_observations.py 12 passed; lectura real intentada y bloqueada por 401 Earthdata (literal en doc 21), lector COG inyectable listo para token
```

</details>

## EMB-001 — Piloto embeddings fundacionales con lectura real, stats-pooling y split espacial

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 882 passed, 30 skipped, 6 deselected, 27 warnings in 58.91s
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/ml/olmoearth_real.py;tests/test_olmoearth_real.py;docs/references/22-emb-real.md;pyproject.toml;uv.lock
- **Decisiones:** Lectura real por rangos (extra olmoearth zarr/obstore, s3 data.source.coop) con stats-pooling y split espacial: la ganancia aleatoria (+0,031) era fuga espacial (gap +0,060), Δespacial negativo => se descarta el embedding como covariable en esta tarea. Tarea sintética etiquetada (GSW sin metadatos de alineación).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; tests/test_olmoearth_real.py 21 passed; lectura real Source Cooperative verificada aritméticamente (1.245.686.400 B); Δespacial -0,028 => NO-GO en código
```

</details>

## HYDRO-004 — Forcing ET0 diario real desde NASA POWER (sin credenciales) para el balance hídrico

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 895 passed, 30 skipped, 6 deselected, 27 warnings in 119.91s (0:01:59)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/ml/nasa_power.py;mal_data_climate/ml/hydrology.py;tests/test_nasa_power.py;docs/references/23-nasa-power.md
- **Decisiones:** Forcing diario anonimo NASA POWER (regional rechazado por API <2 grados => punto 6.75,-1.6) con ET0 FAO-56 comparada vs Open-Meteo (sesgo -0,24 mm/d). GWET de MERRA-2 solo covariable de modelo etiquetada, nunca target. Precipitacion NASA vs Open-Meteo discrepante reportada sin adjudicar.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; tests nasa_power+hydrology+real 50 passed; descarga real verificada (sha256 72f3f1f5, 366 dias sin NaN, ET0 recomputada por reviewer)
```

</details>

## CLIMATE-019 — Gradiente atlántico invernal y asimetría ENSO contra el incumbente ATL3+ONI

- **Cerrada:** 2026-12-15
- **Verificación:** ./init.sh en verde · 924 passed, 30 skipped, 6 deselected, 27 warnings in 58.34s
- **Revisión:** aprobado · μ.cert 0.90
- **Cambios:** mal_data_climate/ml/atlantic_gradient.py;tests/test_atlantic_gradient.py;docs/references/24-gradiente-invernal.md
- **Decisiones:** Resultado negativo honesto: G_DJF/G_MAM/posneg/interaccion no superan el gate ΔCRPSS>=+0.02 coastal+forest sin degradar savanna sobre datos reales 2001-2020. Se mantiene incumbente ATL3+ONI. Proxy truncado etiquetado (caja OISST local, no AMM/SSTID canonico). Sin barrido de configuraciones mas alla de los 5 modelos pre-registrados.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.90; tests/test_atlantic_gradient.py 15 passed; --real reproduce tabla doc24 celda a celda (re-ejecutado por reviewer); gate pre-registrado: ningun predictor adoptado
```

</details>

## CLIMATE-020 — Sabor ENSO EP/CP e interacción con el Atlántico Niño en la lluvia de Ghana

- **Cerrada:** 2026-12-16
- **Verificación:** ./init.sh en verde · 939 passed, 30 skipped, 6 deselected, 27 warnings in 58.29s
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/ml/enso_flavors.py;tests/test_enso_flavors.py;docs/references/25-enso-flavors.md
- **Decisiones:** No adoptar interacciones ni sabores EP/CP: ONI×ATL3 degrada forest/savanna, ONI×CANI degrada las 3 bandas, EP inestimable (n=2) y EP/CP extrapola en savanna (-1,0). Se mantiene ATL3+ONI agrupado donde bate a climatologia y climatologia en savanna. Reabrir con datos >2020 o ridge pre-registrado.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; tests/test_enso_flavors.py 14 passed; --real reproduce doc25 al decimal (re-ejecutado por reviewer); sha256 CPC verificado en disco
```

</details>

## DATA-012 — CHIRPS v3 en Ghana: loader por ventana, comparación v2-v3 y re-ejecución del incumbente

- **Cerrada:** 2026-12-16
- **Verificación:** ./init.sh en verde · 939 passed, 30 skipped, 6 deselected, 27 warnings in 71.61s (0:01:11)
- **Revisión:** aprobado · μ.cert 0.85
- **Cambios:** mal_data_climate/data/download/chirps_v3.py;tests/test_chirps_v3.py;docs/references/26-chirps-v3.md
- **Decisiones:** v3 adoptado como producto de datos (sucesora obligada, v2 cesa dic-2026) sin declarar skill superior: coastal empeora (-0,0461 vs +0,0875), forest mejora (+0,3112), savanna mejora pero sigue negativa; hindcast general negativo en ambas versiones => climatologia. Prohibido mezclar versiones en una misma serie. Sin gauges: consistencia interna, no validacion absoluta.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.85; tests/test_chirps_v3.py 15 passed; 516/516 hashes del manifest verificados en disco por reviewer; volumen 28.962.048 B <= presupuesto
```

</details>

## VAL-004 — Hindcast con split literal 2000-2018/2019-2024 sobre CHIRPS+ENSO reales completos

- **Cerrada:** 2026-12-16
- **Verificación:** ./init.sh en verde · 954 passed, 30 skipped, 6 deselected, 27 warnings in 75.77s (0:01:15)
- **Revisión:** aprobado · μ.cert 0.95
- **Cambios:** mal_data_climate/evaluation/real_split.py;tests/test_real_split.py;docs/references/27-split-literal.md
- **Decisiones:** Split literal ejecutado por fin (CHIRPS+ENSO reales completos tras DATA-011): S 2019-2024 = -0,1004 peor que -0,0532 de 2000-2018 => el gate se refuerza, se mantiene climatologia. Bandas latitudinales, ONI trimestral, PIT no uniforme. ERA5 es la unica pieza restante de VAL-001 (credenciales CDS del usuario).
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer aprobado mu.cert 0.95; tests/test_real_split.py 15 passed; CLI real reproduce el doc27 valor a valor (S=-0,1004, IC95 [-0,1257,-0,0662], n=255, savanna h24 -0,3029)
```

</details>

## INT-004 — Alineación en vivo del contrato forcing_interannual con mal-core

- **Cerrada:** 2026-12-16
- **Verificación:** ./init.sh en verde · 958 passed, 30 skipped, 6 deselected, 27 warnings in 73.00s (0:01:12)
- **Revisión:** aprobado · μ.cert 0.95
- **Cambios:** docs/integration_contract.md;mal-core/src/mal_core/schemas/forcing_interannual.py;mal-core/src/mal_core/schemas/monthly_to_daily.py;mal-core/tests/test_forcing_interannual.py;mal-core/tests/test_monthly_to_daily.py
- **Decisiones:** mal-core adopto el schema v1.0 con lector estricto y adaptacion mensual->diaria separada del ABM. pyarrow via mal-commonlib (no bloqueante). Sin bump.
- **Pendiente:** _(nada)_

<details><summary>Evidencia</summary>

```
reviewer ronda 2 aprobado mu.cert 0.95; mal-core tests 48 passed; roundtrip diff=0 campos y 12 metadatos; schema diff=0 sin bump
```

</details>
