# P1: Empaquetado y Dependencias — pyproject.toml y Wheel

**Prioridad:** Alta | **Etiquetas:** `P1`, `packaging`, `dependencias`, `setuptools`

## Problema
En `pyproject.toml`:
```toml
[tool.setuptools]
packages = ["mal_data_climate"]
```
Esta declaración **no descubre automáticamente subpaquetes**. Los módulos en `mal_data_climate/download/`, `mal_data_climate/ml/`, etc. no se incluyen en el wheel.

## Acciones Requeridas
1. Usar descubrimiento automático de setuptools:
   ```toml
   [tool.setuptools.packages.find]
   where = ["."]
   include = ["mal_data_climate*"]
   ```
2. Comprobar distribución wheel: `pip wheel . -w dist/ && unzip -l dist/*.whl`
3. Verificar que se incluyen TODOS los módulos necesarios
4. Revisar dependencias obligatorias vs opcionales (`[project.optional-dependencies]`)
5. Verificar instalaciones limpias en entornos aislados:
   ```bash
   pip install dist/*.whl
   python -c "import mal_data_climate; print(mal_data_climate.__version__)"
   ```
6. Ejecutar tests usando el paquete instalado, NO desde el directorio del repo

## Dependencias a Revisar Específicamente
| Paquete | ¿Obligatorio? | Módulos que lo usan | Notas |
|---------|---------------|---------------------|-------|
| duckdb | | | |
| requests | | download/ | |
| pyarrow | | export/ | |
| rasterio | | ingest/, features/ | |
| xarray | | ingest/, features/ | |
| rioxarray | | ingest/ | |
| geopandas | | features/ | |
| scipy | | models/, features/ | |
| scikit-learn | | models/ | |

**No añadir dependencias indiscriminadamente.** Comprobar qué módulos las usan realmente.

## Criterios de Aceptación
- [ ] `pip wheel .` genera wheel con todos los submódulos
- [ ] `pip install dist/*.whl` instala limpio en venv aislado
- [ ] Tests pasan ejecutando desde paquete instalado
- [ ] Dependencias opcionales bien definidas (ej. `[dev]`, `[ml]`, `[geo]`)
- [ ] `pyproject.toml` validado con `pip check`

## Referencias
- Auditoría técnica §4.P1
- Roadmap Fase 4