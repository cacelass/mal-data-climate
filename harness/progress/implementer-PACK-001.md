# implementer · PACK-001

- **Fecha:** 2026-12-14
- **Veredicto:** ok

PACK-001: empaquetado correcto. pyproject con setuptools find include mal_data_climate* + namespaces=true + package-data catalogo JSON; deps core/ml/geo/dev segun imports reales (requests/pyarrow/pyyaml a core; sklearn/scipy a ml; rasterio/xarray/netcdf4 a geo; rioxarray/geopandas excluidos 0 imports; setuptools a dev). tests/test_packaging.py 4 passed. Wheel real (81 entradas) y venv limpio verificados por reviewer. uv.lock regenerado (+pyyaml directa en follow-up).
