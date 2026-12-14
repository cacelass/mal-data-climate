# Inventario de módulos — PIPE-001

Inventario del repo `mal-data-climate` levantado para PIPE-001 con
`find mal_data_climate -name '*.py'`, `grep` de `def main`/`__main__`, mapeo
con `tests/test_*.py` y targets del `Makefile`. No incluye `.venv/`, `.git/`,
`agents/` (infraestructura del arnés) ni `__pycache__`.

> **Nota de corte (trabajo en paralelo).** El repo tenía 57 `.py` en el
> paquete al empezar PIPE-001. Durante la ejecución, otros agentes crearon
> en paralelo `bm/`, `evaluation/`, `validation/` y dos módulos de `ml/`
> (9 ficheros más): se incluyen abajo clasificados como EXPERIMENTAL
> (recién creados, pendientes de su cierre/revisión; PIPE-001 no los
> cablea). Si el corte vuelve a moverse, recontar con el `find` de arriba.

## Clases

| Clase | Criterio aplicado |
|---|---|
| **PRODUCCIÓN** | Pieza estable del pipeline científico real: datos reales (CHIRPS/DEM/ENSO/GSW), catálogo de regiones, features por celda o contrato, con tests y uso desde el `Makefile`/notebooks, o marcador de paquete vacío. |
| **EXPERIMENTAL** | Hipótesis de investigación (IDs `CLIMATE-xxx`/`GLOBAL-xxx`): tiene tests nominales pero **no** está cableada en ningún pipeline único y puede cambiar de diseño. |
| **DEPRECADO** | Pipeline genérico de plantilla (clasificación tabular `dataset.csv`/`target`, PCA/UMAP/KNN/RF/XGB) ajeno al objetivo científico, stubs vacíos, o código supersedido; se conserva archivado, no se ejecuta desde el pipeline único. |
| **TEST** | Ficheros bajo `tests/` y el soporte de mutation testing. |

## Resumen numérico

| Ámbito | PRODUCCIÓN | EXPERIMENTAL | DEPRECADO | TEST |
|---|---:|---:|---:|---:|
| `mal_data_climate/*.py` (67: snapshot PIPE-001 + 9 creados en paralelo) | 30 | 28 | 9 | 0 |
| Raíz / notebooks / tools / docs | 1 (`docs/source/conf.py`) | 6 (notebooks) | 3 (`main.py` shim, `examples/main_legacy.py`, `tasks.py`) | 2 (`tools/`) |
| `tests/` | 0 | 0 | 0 | 59 (57 `test_*.py` + `conftest.py` + `__init__.py`) |

## Paquete `mal_data_climate/`

### Raíz del paquete

| Módulo | Clase | Justificación breve |
|---|---|---|
| `mal_data_climate/__init__.py` | PRODUCCIÓN | Marcador de paquete vacío. |
| `mal_data_climate/pipeline.py` | PRODUCCIÓN | **Nuevo en PIPE-001**: pipeline único (`status`/`download`/`features` delegan en piezas reales; `train`/`predict`/`evaluate`/`export` informan de no-disponible; `legacy` archivado). |
| `mal_data_climate/abm_contract.py` | PRODUCCIÓN | Contrato real con mal-core ABM (`test_abm_contract.py`). |

### `mal_data_climate/data/` (PRODUCCIÓN salvo nota)

| Módulo | Clase | Justificación breve |
|---|---|---|
| `data/__init__.py` | PRODUCCIÓN | Marcador de paquete vacío. |
| `data/analog.py` | PRODUCCIÓN | Trayectorias Monte Carlo por años-análogo con coherencia espacial (`test_analog.py`). |
| `data/bits.py` | PRODUCCIÓN | Serie diaria seco/húmedo empaquetada a 1 bit/celda-día (`test_bits.py`). |
| `data/budget.py` | PRODUCCIÓN | Presupuesto de disco 10 GB con CLI propia; lo usa `make data-purge` (`test_budget.py`). |
| `data/chirps_cog.py` | PRODUCCIÓN | Lectura CHIRPS diario por ventana COG sin materializar, INT-002 (`test_chirps_cog.py`). |
| `data/depressions.py` | PRODUCCIÓN | Detección de depresiones a 30 m en ventana DEM (`test_depressions.py`). |
| `data/eda_report.py` | PRODUCCIÓN | Informe EDA reproducible con fugas controladas (`test_eda_report.py`, `test_eda_report_numbers.py`). |
| `data/forcing.py` | PRODUCCIÓN | Forcing interanual con dimensión de miembro (`test_forcing.py`). |
| `data/parquet.py` | PRODUCCIÓN | Derivados Parquet ZSTD con CLI `main(argv)` (`test_parquet.py`). |
| `data/region_package.py` | PRODUCCIÓN | Paquete de región build/inspect/status desde spec declarativo (`test_region_package.py`). |
| `data/regions.py` | PRODUCCIÓN | Catálogo de regiones/AOI del que depende la descarga (`test_regions.py`). |
| `data/window.py` | PRODUCCIÓN | Lectura por ventana de COG remotos (`test_window.py`). |
| `data/make_dataset.py` | DEPRECADO | Carga genérica `dataset.csv` con DuckDB de la plantilla; sin `main`/`__main__`; solo lo usan el legacy `main.py`, `tasks.py` y sus tests. |
| `data/download/__init__.py` | PRODUCCIÓN | Exports de loaders de descarga (incl. `download_era5`). |
| `data/download/__main__.py` | PRODUCCIÓN | Entry `python -m mal_data_climate.data.download`. |
| `data/download/base.py` | PRODUCCIÓN | Infra común de descarga: AOI, rejilla, HTTP, manifest (`test_download_base.py`). |
| `data/download/chirps.py` | PRODUCCIÓN | CHIRPS v2.0 mensual/diario real (`test_download_chirps.py`). |
| `data/download/cli.py` | PRODUCCIÓN | CLI `main(argv)->int` que usa `make data-download`; el pipeline único delega aquí. |
| `data/download/dem.py` | PRODUCCIÓN | Copernicus DEM GLO-30 real (`test_download_dem.py`). |
| `data/download/enso.py` | PRODUCCIÓN | Índices ENSO NOAA (`test_download_enso.py`). |
| `data/download/jrc_gsw.py` | PRODUCCIÓN | JRC Global Surface Water v1.3 (`test_download_jrc_gsw.py`). |
| `data/download/era5.py` | EXPERIMENTAL | Implementado pero sin credenciales CDS en la máquina, fuera de `DATASETS` del CLI y sin test nominal; falla ruidosamente a propósito. |

### `mal_data_climate/features/`

| Módulo | Clase | Justificación breve |
|---|---|---|
| `features/__init__.py` | PRODUCCIÓN | Marcador de paquete vacío. |
| `features/cell_features.py` | PRODUCCIÓN | Tabla por celda determinista y sin fuga temporal; es lo que ejecuta `make features` (`python -m …cell_features`), `test_cell_features.py`; el pipeline único delega aquí. |
| `features/build_features.py` | DEPRECADO | Preproceso genérico de plantilla (PCA/KMeans/IsolationForest/LabelSpreading) para `dataset.csv`/`target`; sin `main`/`__main__`; solo legacy + `test_build_features.py`. |

### `mal_data_climate/habitat/` e `integration/` (sin `__init__.py`: paquetes namespace)

| Módulo | Clase | Justificación breve |
|---|---|---|
| `habitat/query.py` | PRODUCCIÓN | Consulta de hábitat HAB-001 (`HabitatQuery`) usada por notebooks 01/02 (`test_habitat_query.py`); falta `__init__.py`. |
| `integration/contract_map.py` | PRODUCCIÓN | Mapa dataset→loader/unidades/nodata/manifest y `verify_contract()` anti-drift (`test_integration_contract.py`); falta `__init__.py`. |

### `mal_data_climate/ml/` — EXPERIMENTAL (salvo nota)

Biblioteca de hipótesis de investigación: cada módulo trae su propio
`main(argv)` y su test nominal, pero ninguno está cableado en el `Makefile`
ni en un pipeline único; se promueven a producción uno a uno validando
contra `SCOPE-001` (ver plan de migración).

| Módulo | Clase | Justificación breve |
|---|---|---|
| `ml/__init__.py` | EXPERIMENTAL | Marcador del subpaquete de investigación. |
| `ml/climate_model.py` | EXPERIMENTAL | Modelo híbrido matriz de transición + ML (LightGBM); paraguas de los experimentos. |
| `ml/hmm.py` | EXPERIMENTAL | NHMM de estados latentes, CLIMATE-004. |
| `ml/markov2.py` | EXPERIMENTAL | Markov orden 2 para rachas, CLIMATE-005. |
| `ml/particle_filter.py` | EXPERIMENTAL | Filtro de partículas mensual auto-correctivo, CLIMATE-008. |
| `ml/predictability.py` | EXPERIMENTAL | Techo de predictibilidad, CLIMATE-003. |
| `ml/pooling.py` | EXPERIMENTAL | Pooling jerárquico estilo Maher, CLIMATE-002. |
| `ml/transition_pool.py` | EXPERIMENTAL | Pool incremental de matriz de transición, GLOBAL-005. |
| `ml/teleconnections.py` | EXPERIMENTAL | Modos de teleconexión para NHMM, CLIMATE-006. |
| `ml/hybrid_seas5.py` | EXPERIMENTAL | Híbrido estadístico-dinámico SEAS5, CLIMATE-007. |
| `ml/skill_gate.py` | EXPERIMENTAL | Gate de skill por bioma con kill switch, CLIMATE-009. |
| `ml/priority_index.py` | EXPERIMENTAL | Índice de prioridad de depresiones, CLIMATE-010. |
| `ml/scenarios.py` | EXPERIMENTAL | Escenarios what-if de calentamiento, CLIMATE-011. |
| `ml/extremes.py` | EXPERIMENTAL | Extremos GEV/GPD de rachas húmedas, CLIMATE-012. |
| `ml/epidemic_frontier.py` | EXPERIMENTAL | Descarga por frente epidémico, GLOBAL-011. |
| `ml/exploration.py` | EXPERIMENTAL | Bucle de exploración por punto, GLOBAL-004. |
| `ml/daily_cost_strategy.py` | EXPERIMENTAL | Estrategia de coste de la serie diaria, GLOBAL-007. |
| `ml/enso_scenarios.py` | EXPERIMENTAL | Escenarios ENSO a 24 meses como distribución de fase (en paralelo); proyección condicional, no predicción. |
| `ml/pilot.py` | EXPERIMENTAL | Piloto de presupuesto de disco GLOBAL-012 sobre descargas simuladas (sin red en este entorno). |

### `mal_data_climate/bm/`, `evaluation/`, `validation/` (creados en paralelo durante PIPE-001)

| Módulo | Clase | Justificación breve |
|---|---|---|
| `bm/__init__.py` | EXPERIMENTAL | Exports de la frontera Python↔BM (BM-001, en creación paralela). |
| `bm/contract.py` | EXPERIMENTAL | Contrato `BmInput`/`BmOutput` versionado (`SCHEMA_VERSION`); aún sin binario C++ real. |
| `bm/runner.py` | EXPERIMENTAL | Frontera única `run_bm(engine, entrada)` por Protocol; hoy solo satisfecha por el stub. |
| `bm/stub.py` | EXPERIMENTAL | Motor stub determinista sin binario; su docstring dice explícitamente que NO es el modelo científico. |
| `evaluation/walk_forward.py` | EXPERIMENTAL | Walk-forward temporal anti-fuga (VAL-001, en paralelo); paquete namespace sin `__init__.py`, aún no cableado en `pipeline.py`. |
| `validation/__init__.py` | EXPERIMENTAL | Exports del validador de contratos CAT-001 (en paralelo; PIPE-001 no lo cablea). |
| `validation/dataset_contracts.py` | EXPERIMENTAL | Catálogo `config/datasets.yaml` + validación temprana con CLI (`test_dataset_contracts.py`); entrada paralela pendiente de cierre. |

### `mal_data_climate/models/`

| Módulo | Clase | Justificación breve |
|---|---|---|
| `models/__init__.py` | PRODUCCIÓN | Marcador de paquete vacío (el contenido legacy se clasifica aparte). |
| `models/train_model.py` | DEPRECADO | Entrenador genérico RF/GB/XGB/LGBM/SVM/KNN por estrategia PCA/UMAP del legacy; `main()` sin argv; solo lo invocan legacy/`make train`/`tasks.py`. |
| `models/predict_model.py` | DEPRECADO | Evaluación e interacción (`try_model()`) del clasificador genérico; sin `main`/`__main__`; solo legacy. |
| `models/calibrate.py` | DEPRECADO | Stub vacío (1 línea); su test también está vacío. |
| `models/conformal.py` | DEPRECADO | Stub vacío (1 línea); su test también está vacío. |
| `models/explain.py` | DEPRECADO | Stub vacío (1 línea); su test también está vacío. |

### `mal_data_climate/utils/` y `visualization/`

| Módulo | Clase | Justificación breve |
|---|---|---|
| `utils/__init__.py` | PRODUCCIÓN | Marcador de paquete vacío. |
| `utils/paths.py` | PRODUCCIÓN | Rutas canónicas del proyecto (`DATA_DIR`, `MODELS_DIR`, …) usadas por todo; ojo: crea directorios al importarse. |
| `utils/cost_tracker.py` | EXPERIMENTAL | Seguimiento de coste GLOBAL-010 con CLI propia; instrumentación de investigación aún no cableada. |
| `visualization/__init__.py` | DEPRECADO | Marcador vacío del paquete que solo servía al legacy. |
| `visualization/visualize.py` | DEPRECADO | Plots genéricos (distribuciones, PCA, UMAP, importancia RF) del legacy; sin `main`; fuera del pipeline científico. |

## Fuera del paquete

| Módulo | Clase | Justificación breve |
|---|---|---|
| `main.py` (raíz) | DEPRECADO | **PIPE-001**: era el pipeline genérico interactivo (`--pipeline`/prompt, `dataset.csv`, estrategias PCA/UMAP/…). Ahora es un shim que avisa y delega en `mal_data_climate.pipeline`. |
| `examples/main_legacy.py` | DEPRECADO | Contenido original de `main.py` archivado tal cual (+ cabecera de archivo); referencia histórica, no se ejecuta desde el pipeline único. |
| `tasks.py` | DEPRECADO | Invoke legado: lanza `python -m` sobre módulos sin `__main__` (`make_dataset`, `build_features`, `predict_model`) y compone un `pipeline` que no ejecuta nada; supersedido por `Makefile` + `pipeline.py`. |
| `notebooks/00_datos.py` | EXPERIMENTAL | Script EDA NB-001 (qué datos hay para Ghana). |
| `notebooks/01_charcos.py` | EXPERIMENTAL | Script EDA/hábitat NB-001 sobre `HabitatQuery`. |
| `notebooks/02_abm_loop.py` | EXPERIMENTAL | Script del bucle pregunta-respuesta ABM↔hábitat NB-001. |
| `notebooks/0-0-David Fierrez Mazuera-DescargaDatos.ipynb` | EXPERIMENTAL | Notebook EDA de descarga de datos. |
| `notebooks/0-1-David Fierrez Mazuera-ProcesamientoDatos.ipynb` | EXPERIMENTAL | Notebook EDA de procesamiento (aún referencia módulos legacy). |
| `notebooks/0-2-David Fierrez Mazuera-Ejecucion.ipynb` | EXPERIMENTAL | Notebook EDA de ejecución (aún referencia módulos legacy). |
| `tools/__init__.py` | TEST | Marcador del paquete de herramientas de calidad. |
| `tools/mutate.py` | TEST | Mutation testing sin dependencias: muta código en sitio con backup y restaura siempre; soporte de tests, no producto. |
| `docs/source/conf.py` | PRODUCCIÓN | Configuración Sphinx de la documentación (fuera del producto, pero vigente). |
| `tests/test_*.py` (57 ficheros) | TEST | Suite por módulo; patrón: un test nominal por módulo de producción/experimental (incluye los paralelos `test_bm_contract.py`, `test_dataset_contracts.py`, `test_packaging.py`, `test_pilot.py`). |
| `tests/conftest.py` | TEST | Fixtures compartidas. |
| `tests/__init__.py` | TEST | Marcador de paquete vacío. |
| `tests/test_calibrate.py`, `test_conformal.py`, `test_explain.py` | TEST | Vacíos (1 byte), en espejo de los stubs vacíos de `models/`: no protegen nada. |
| `tests/test_pipeline.py` | TEST | **Nuevo en PIPE-001**: `--help`, `main([])`, `status`, etapas no-disponibles, delegación `download --list` y archivo del legacy. |

## Estructura objetivo (orientativa, no ejecutada en PIPE-001)

Otros agentes crean en paralelo `features/`, `evaluation/` y `export/`; esta
es la foto objetivo orientativa, **sin reorganización destructiva**:

```
mal_data_climate/
  pipeline.py          # único entrypoint: status/download/features/… (PIPE-001)
  download/            # ← data/download (base, chirps, dem, enso, gsw, cli)
  ingest/              # ← loaders/window/parquet/region_package/budget/regions
  features/            # cell_features (producción) + nuevas features versionadas
  models/              # train/predict científicos cuando existan (no el legacy)
  evaluation/          # métricas/gates (en creación paralela)
  export/              # exportación a mal-core/ABM (en creación paralela)
  ml/                  # laboratorio experimental hasta promover piezas
  habitat/ integration/ utils/
  data/                # se mantiene hasta migrar con shims de compatibilidad
examples/
  main_legacy.py       # histórico deprecado (PIPE-001)
main.py                # shim de deprecación → mal_data_climate.pipeline
```

## Plan de migración incremental (sin reorganización destructiva)

1. **Congelar el legacy (hecho en PIPE-001).** Original de `main.py` en
   `examples/main_legacy.py`; raíz = shim que delega en `pipeline.py`;
   `pipeline.py` solo orquesta `download`/`features` reales y declara
   `train`/`predict`/`evaluate`/`export` no-disponibles (código 2).
2. **Recablear entradas vivas (fuera de PIPE-001).** `Makefile` (`make run`,
   `make profile`, comentario de la sección pipeline), `README.md` y
   `tasks.py` (retirar o reescribir sobre `pipeline.py`) deben dejar de
   apuntar a `main.py`/módulos legacy. Verificado por `grep -rn "main\.py"`.
3. **Crear paquetes destino con shims.** Al crear `download/ingest/features/
   models/evaluation/export`, dejar en el sitio viejo un re-export de una
   línea (`from … import *`) durante un ciclo; prohibido mover-y-borrar.
   Añadir `__init__.py` a `habitat/` e `integration/` o documentar paquetes
   namespace.
4. **Promover `ml/` pieza a pieza.** Cada módulo experimental pasa a
   producción solo con: criterio de `SCOPE-001` superado en datos reales,
   test que muerda (mutation), y subcomando cableado en `pipeline.py` con
   su test. Hasta entonces permanece en `ml/`.
5. **Resolver stubs.** `models/calibrate.py`, `conformal.py`, `explain.py`
   se implementan con test propio o se retiran; nunca quedan como ficheros
   vacíos (hoy sus tests también están vacíos).
6. **Retirar el legacy solo al final.** Cuando `grep` no encuentre
   referencias vivas a `make_dataset/build_features/train_model/
   predict_model/visualize` fuera de tests históricos y de
   `examples/main_legacy.py`, se propone borrar el legacy en una feature
   propia con su evidencia; PIPE-001 no borra nada.
