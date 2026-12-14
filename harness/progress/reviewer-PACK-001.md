# reviewer · PACK-001

- **Fecha:** 2026-12-14
- **Veredicto:** aprobado
- **Certeza:** 0.80

## Criterios (rúbrica R-1..R-6)
R-1: cumplido — (1) tomllib: [tool.setuptools.packages.find] include=["mal_data_climate*"] + namespaces=true. (2) Wheel real construido por el reviewer en copia /tmp (pip wheel --no-build-isolation): 81 entradas, missing __init__ subpkgs=[], habitat/query.py + integration/contract_map.py + data/catalog/regions.v1.json presentes. (3) venv limpio en /tmp (--no-deps): find_spec resuelve habitat.query, integration.contract_map, ml, data.download, utils dentro del site-packages del venv; catalogo via importlib.resources OK. (4) PARCIAL: el test no usa subprocess ni corre desde paquete instalado; la evidencia instalable la aporta el smoke del reviewer en venv, no el test. (5) Extras ml/geo/dev en METADATA del wheel con marcadores correctos. (6) pip check: No broken requirements found (exit 0). Tests: comando exacto OMP... pytest tests/test_packaging.py -q = 4 passed; ruff clean; tomllib parse OK.
R-2: cumplido — revertir el cambio (packages=["mal_data_climate"] legacy) rompe test_setuptools_find_config (KeyError/assert) y los tests de deps. Matiz no bloqueante: el test NO pinea namespaces=true ni package-data (llama find_namespace_packages directamente), una reversion parcial de solo esas dos lineas pasaria en verde.
R-3: cumplido — config en pyproject (sitio canonico setuptools), test en tests/. Namespaces justificado: habitat/ e integration/ sin __init__.py pero importados como paquete (tests/test_habitat_query.py, test_integration_contract.py, notebooks). package-data justificado: data/regions.py lee data/catalog/regions.v1.json via Path(__file__).
R-4: cumplido — diff acotado a pyproject (bloques setuptools + deps) y tests/test_packaging.py nuevo. uv.lock aparece modificado (22+/12-) pero el diff es solo el sync mecanico de los extras ml/geo de esta feature + version, sin churn ajeno (surgido tras uv run en esta sesion/ultimo test).
R-5: cumplido — sin abstracciones nuevas; solo config + test.
R-6: cumplido — grep de secretos/rutas absolutas en ficheros tocados: sin coincidencias; el test deriva rutas de Path(__file__).

Coherencia deps: sklearn/scipy fuera de core (tomllib core_has_sklearn=False; 39 imports reales en features/models/ml/visualization/habitat/data -> extra ml). rasterio/xarray/netcdf4 -> geo (imports reales en data/download, window, regions). rioxarray/geopandas: 0 imports en mal_data_climate/, excluidos correctamente. requests+pyarrow a core justificados (imports top-level en download/base, chirps, make_dataset / data/forcing, parquet).

## Bloqueantes
(none)

## No bloqueante
- Criterio 4 parcial por diseno del test (sin subprocess): aceptado apoyandose en wheel real + venv del reviewer; exigir en el futuro pinear namespaces=true y package-data en test_setuptools_find_config (2 asserts) para que una reversion parcial muerda.
- Gate completo (init.sh) lanzado en esta sesion y abortado a los ~10 min por alcance acotado del lider y carga paralela de otros agentes; GATE-1 lo re-ejecuta harness finish — confirmar verde al cerrar. Por eso mu.cert=0.8 y no mas.
