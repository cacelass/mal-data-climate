# Contrato de integración v1.0 — `forcing_interannual.parquet`

**Productor:** mal-data-climate · **Consumidor:** MalariaSentinel (`mal-core`)
**Artefacto:** un único Parquet por entrega, `forcing_interannual.parquet`
**Versión del schema:** `1.0` · **Implementación:** `mal_data_climate/export/forcing.py`
**Base:** spec de `github-issues/07-integracion-malariasentinel.md` y el mapa de INT-001
(`mal_data_climate/integration/contract_map.py`); ver «Estado de alineación» al final.

mal-data-climate exporta el forcing climático/hidrológico interanual a
MalariaSentinel sin dependencias circulares y sin duplicar lógica
epidemiológica: el módulo de exportación usa solo la stdlib y pyarrow, y
nunca importa `mal_core`.

## Campos (una fila por `member_id` × `cell_id` × `month`)

| Campo | Tipo Parquet | Nulo | Unidad | Rango / regla |
|-------|--------------|------|--------|---------------|
| `member_id` | int32 | no | — | `>= 0`; id de la trayectoria/miembro del ensemble |
| `cell_id` | string | no | — | no vacío; esquema espacial según `spatial_reference` (p. ej. H3) |
| `month` | int32 | no | YYYYMM | `202601` = ene-2026; mes `01`–`12` |
| `precip_mm` | float32 | sí | mm/month | `>= 0` |
| `temperature_c` | float32 | sí | degC | `[-80, 70]` |
| `soil_moisture` | float32 | sí | m3/m3 | `[0, 1]` (fracción volumétrica) |
| `water_persistence_days` | int16 | sí | days | `[0, 31]` (dentro del mes de la fila) |
| `activation_pred` | float32 | sí | 1 (probability) | `[0, 1]` |
| `uncertainty` | float32 | sí | 1 (probability std-dev) | `[0, 1]` |
| `source_quality` | float32 | sí | 1 (dimensionless score) | `[0, 1]` |

Reglas:

- La clave `(member_id, cell_id, month)` es única; el exportador rechaza duplicados.
- **Nodata explícito** = `null` en Parquet (en Python, `None`). `NaN`/`inf` se
  rechazan siempre, antes de escribir y al releer. Los identificadores
  (`member_id`, `cell_id`, `month`) nunca son nodata.
- Se conserva la dimensión miembro fila a fila (GLOBAL-009): quien consume
  puede reconstruir un escenario espacialmente coherente eligiendo un
  `member_id`, sin romper el artefacto en cuantiles por celda.
- Tipos estrictos: `bool` no vale por entero, no se aceptan strings numéricos
  ni floats para campos enteros.

## Metadatos del Parquet (schema metadata)

Todos obligatorios; valores `str` salvo indicación (JSON donde aplica):

| Clave | Contenido |
|-------|-----------|
| `schema_version` | `"1.0"` (fijo por esta versión del contrato) |
| `dataset_version` | versión del dataset de entrada, p. ej. `v2026.12` |
| `model_version` | modelo productor, p. ej. `markov-hmm-v3` |
| `run_id` | UUID v4 generado por la entrega |
| `timestamp` | instante de generación, ISO8601 con zona |
| `spatial_reference` | CRS/esquema de `cell_id`, p. ej. `EPSG:4326` / `EPSG:4326 / H3 res 8` |
| `units` | JSON `str->str`; debe definir todos los campos medidos (ver tabla) |
| `provenance` | fuentes, p. ej. `CHIRPS+ERA5+ENSO+DEM+GSW+SoilGrids` |
| `input_hashes` | JSON `str->str` con el hash (`sha256:…`) de cada entrada |
| `config_hash` | `sha256:<hex>` de la config serializada (JSON canónico: claves ordenadas, separadores fijos) |
| `forecast_origin` | origen del pronóstico: `YYYY-MM-DD` o `YYYYMM` |
| `forecast_horizon_months` | entero `> 0` (p. ej. `24`) |

## Uso

```python
from mal_data_climate.export.forcing import (
    ForcingMetadata, ForcingRecord, read_forcing, write_forcing,
)

records = [ForcingRecord(member_id=0, cell_id="875fb4664", month=202601,
                         precip_mm=85.5, temperature_c=26.5, soil_moisture=0.32,
                         water_persistence_days=9, activation_pred=0.42,
                         uncertainty=0.11, source_quality=0.87)]
metadata = ForcingMetadata(
    dataset_version="v2026.12", model_version="markov-hmm-v3",
    provenance="CHIRPS+ERA5+ENSO+DEM+GSW+SoilGrids",
    forecast_origin="2026-01-01", forecast_horizon_months=24,
    input_hashes={"chirps_monthly": "sha256:…"}, config={"seed": 7},
)
path = write_forcing(records, "forcing_interannual.parquet", metadata=metadata)
dataset = read_forcing(path)  # relee verificando campos, tipos y metadatos
```

Si la ruta no termina en `.parquet`, se trata como directorio y dentro se
escribe `forcing_interannual.parquet`. La escritura es atómica (`.part` +
rename) y valida antes de escribir nada.

Demo con forcing sintético (etiquetado, en un Parquet temporal que se relee):

```bash
python -m mal_data_climate.export.forcing --demo
```

`read_forcing` devuelve `ForcingDataset(records, metadata)` y falla con un
error claro si: falta alguna clave de metadatos, `schema_version != "1.0"`,
el schema difiere del contrato (nombre/tipo/nullable), hay duplicados, o
una fila incumple rangos/tipos (incluido NaN). Las claves de metadatos
desconocidas se ignoran (compatibilidad hacia adelante de metadatos).

## Responsabilidades

| mal-data-climate (productor) | mal-core (consumidor) |
|------------------------------|------------------------|
| Adquisición, limpieza y armonización de datos climáticos | Simulación epidemiológica y motor ABM |
| Variables climáticas e hidrológicas (`precip_mm`, `temperature_c`, `soil_moisture`, `water_persistence_days`) | Dinámica de transmisión y modelado de poblaciones |
| Modelos climáticos y simulación probabilística por miembro | Integración ambiental y evaluación epidemiológica |
| `activation_pred`, `uncertainty`, `source_quality` y su calibración | Interpretación epidemiológica del forcing (no la redefine) |
| Exportación versionada, validación de rangos/tipos y procedencia (§ metadatos) | Lectura del artefacto sin errores y rechazo de versiones no soportadas |

Nada de epidemiología en el exportador (nada de R₀, vectores ni ABM);
nada de clima en mal-core más allá de consumir estas columnas.

## Versionado y breaking changes

El contrato sigue semver sobre `schema_version` (`MAJOR.MINOR`):

- **Breaking (MAJOR, p. ej. `2.0`):** renombrar o eliminar un campo; cambiar
  su tipo Parquet o su unidad; endurecer rangos o nullabilidad; cambiar la
  semántica de `member_id`/`cell_id`/`month`; eliminar una clave de
  metadatos. Exige bump de `schema_version`, actualizar productor y lector,
  y declarar la migración en este documento. Los lectores v1 deben rechazar
  un `2.0` (lo hacen: `schema_version` desconocida es error).
- **Compatible (MINOR, p. ej. `1.1`):** añadir una clave de metadatos
  (ignorada por lectores anteriores), añadir un campo nuevo *al final* solo
  cuando el lector de esa minor ya lo espera, o aflojar una validación.
  Un lector `1.x` no debe aceptar a ciegas un schema con columnas extra.
- **Sin bump:** cambios de valores dentro de los rangos vigentes, de
  `dataset_version`/`model_version`, o de documentación.

Política: nunca se reutiliza un número de versión; el productor anuncia el
bump antes de publicar el primer artefacto con él; durante una transición
MAJOR pueden coexistir ficheros `1.0` (lectores viejos) y `2.0` (nuevos)
durante una ventana acordada, identificados solo por `schema_version`.

## Estado de alineación

Al implementar INT-003 no se encontró un `mal-core/schemas/` en el repo
hermano `../mal-core` del workspace (sin referencias a
`forcing_interannual`), así que el contrato se fijó desde el spec INT-003 /
issue 07 y el mapa INT-001 (loaders, unidades y manifest de mal-commonlib).

**INT-004 (2026-12-16) alineación consumada:** mal-core adoptó el contrato.
La contraparte existe en `mal-core/src/mal_core/schemas/`:
`forcing_interannual.py` (constantes `SCHEMA_VERSION="1.0"`, `FIELD_NAMES`
de los 10 campos en el mismo orden, `REQUIRED_METADATA_KEYS` de las 12
claves, `DEFAULT_UNITS`, validación estricta y lector
`read_forcing_interannual`) y `monthly_to_daily.py` (adaptación
mensual→diaria separada del contrato y documentada como aproximación; no
entra en el camino del ABM, que sigue alimentándose del NetCDF diario).

Verificación (reviewer de INT-004, 2026-12-16):
- **Diff de schema = 0**: constantes del productor vs consumidor idénticas
  (campos, orden, metadatos, unidades, versión `1.0`).
- **Roundtrip real**: `write_forcing` (mal-data-climate) →
  `read_forcing_interannual` (mal-core): diff de campos = 0 (solo la
  cuantización float32 esperada) y diff de metadatos = 0 en las 12 claves;
  la fila nodata se lee como `None`.
- **Sin bump**: el contrato sigue en v1.0 porque no hubo diferencia.
- Tests de mal-core: 48 passed (`test_forcing_interannual.py` +
  `test_monthly_to_daily.py`).
- `pyarrow` no es dependencia directa de mal-core, pero `mal-commonlib` ya
  la requiere (`pyarrow>=15`), así que el lector la encuentra siempre; el
  import es perezoso con error explicativo.

La evidencia previa de la ausencia (2026-12-15), el diff contra
`DailyForcing` del ABM y la propuesta original están en
`docs/references/18-int004-alineacion.md`. Si el schema de mal-core
cambia, se ajusta aquí con bump de versión según la política anterior, no
en silencio.
