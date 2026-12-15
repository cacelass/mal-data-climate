# INT-004 — Alineación en vivo del contrato `forcing_interannual` v1.0 con mal-core

**Fecha de verificación:** 2026-12-15 · **Alcance:** solo lectura en el repo
hermano `../mal-core` (`/home/cancelas/Proyectos/MalariaSentinel/mal-core`);
en este repo solo se toca esta nota y el §«Estado de alineación» de
`docs/integration_contract.md`. Productor: `mal_data_climate/export/forcing.py`
(INT-003). Árbol verificado: `git -C ../mal-core log -1` →
`5538b74 chore: update mal-data-climate submodule (RESEARCH-001 done)`
(mal-core es subdirectorio del monorepo `MalariaSentinel`).

## Veredicto

**Diff = sin contraparte que alinear.** Hoy (2026-12-15) mal-core sigue sin
`schemas/`, sin schema versionado, sin lector Parquet/pyarrow y sin ninguna
referencia a `forcing_interannual` ni a los 10 nombres de campo del contrato
v1.0. Lo único llamado «forcing» es el `DailyForcing` **diario** del ABM
(`pool_hydrology.py`/`.hpp`), un struct en memoria por parche/día, no un
schema de fichero: no es una contraparte del Parquet mensual interanual.

Por tanto:

- **No hay diff campo a campo que resolver ni bump de `schema_version`:**
  el contrato v1.0 queda como estaba. Adaptar el exportador a un schema
  inexistente sería inventar consumo en mal-core.
- La alineación queda cerrada como **ausencia verificada con evidencia +
  propuesta concreta** para mal-core (§ Propuesta), no como lectura en vivo.
- El roundtrip `write_forcing`→`read_forcing` de **este** repo sí se
  re-ejecutó en vivo (§ Roundtrip). Con lector de mal-core no se pudo
  contrastar nada: no existe (§ Evidencia).

## Evidencia de búsqueda en mal-core (reproducible, solo lectura)

171 ficheros en total bajo `mal-core/` (excluidos `.git/`, `.pytest_cache/`,
`__pycache__/`). Comandos ejecutados el 2026-12-15:

```bash
MC=/home/cancelas/Proyectos/MalariaSentinel/mal-core
find "$MC" -type d  -iname '*schema*'                 # → sin resultados
find "$MC" -type f  -iname '*schema*'                 # → sin resultados
find "$MC" -type f \( -iname '*forcing*' -o -iname '*parquet*' \
                     -o -iname '*.parquet' -o -iname '*arrow*' \)
                                                    # → sin resultados
for pat in forcing_interannual schema_version parquet pyarrow precip_mm \
           temperature_c soil_moisture water_persistence activation_pred \
           source_quality member_id ForcingRecord write_forcing \
           read_forcing mal_data_climate mal-data-climate; do
  grep -rni --exclude-dir=.git --exclude-dir=.pytest_cache \
            --exclude-dir=__pycache__ "$pat" "$MC" | wc -l
done
grep -rni … 'forcing' "$MC"        # 39 hits, todos DailyForcing del ABM (ver abajo)
grep -rn  … 'def (read|load)_' "$MC/src" | grep -iE 'forcing|parquet'   # → 0
grep -rni … -E 'arrow|parquet' "$MC"/pyproject.toml \
    "$MC"/src/mal_core/abm/CMakeLists.txt \
    "$MC"/src/mal_core/abm/src/CMakeLists.txt        # → 0
```

Resultados: **0 hits** para cada patrón del contrato (`forcing_interannual`,
`schema_version`, `parquet`, `pyarrow`, los 10 campos, `member_id`,
`ForcingRecord`, `write_forcing`/`read_forcing` y cualquier mención a este
repo). Salvedades honestas, verificadas a mano:

- `cell_id`: **1 hit** en un comentario —
  `src/mal_core/abm/src/aquatic_cohort_bank.cpp:279`
  («lookup uses the cohort's patch_id via cell_id (resolved in
  patch_to_cell)»). No es un campo de schema: es vocabulario interno del
  ABM para resolver parche→(fila, columna).
- `schema` (20 hits): solo cosas ajenas al contrato — `_flags_schema` del
  wrapper del ABM, el schema v3.1 del `manifest.json` de descargas, el
  schema YAML de escenarios (`mal_core/scenario.py`) y el schema Pydantic
  del veredicto LLM de scoring. Ninguno describe un Parquet de forcing.
- `pyproject.toml` de mal-core: dependencias `numpy`, `rasterio`, `typer`,
  `pydantic`, `pyyaml`, `pytest` (+ grupos opcionales). **Ni `pyarrow` ni
  parquet en ningún sitio** (ni Python ni CMake/C++), así que ni siquiera
  podría leer el artefacto hoy sin añadir dependencia.

Estructura real de `mal_core/` (sin paquete de schemas/export):
`abm/` (motor C++ + Python), `download/`, `ingest/`, `prediction/`,
`scoring/`, `training/`, `cli.py`, `server.py`, `scenario.py`.

## El contrato v1.0 contra el que se buscó contraparte

Fuente: `docs/integration_contract.md` + constantes de
`mal_data_climate/export/forcing.py` (`SCHEMA_VERSION`, `FIELD_NAMES`,
`REQUIRED_METADATA_KEYS`, `DEFAULT_UNITS`). Una fila por
`member_id` × `cell_id` × `month`; nodata explícito = `null` (nunca NaN):

| Campo | Tipo Parquet | Nulo | Unidad | Regla |
|---|---|---|---|---|
| `member_id` | int32 | no | — | `>= 0`; trayectoria del ensemble (GLOBAL-009) |
| `cell_id` | string | no | — | no vacío; esquema según `spatial_reference` |
| `month` | int32 | no | YYYYMM | `202601` = ene-2026 |
| `precip_mm` | float32 | sí | mm/month | `>= 0` |
| `temperature_c` | float32 | sí | degC | `[-80, 70]` |
| `soil_moisture` | float32 | sí | m3/m3 | `[0, 1]` (volumétrica) |
| `water_persistence_days` | int16 | sí | days | `[0, 31]` dentro del mes |
| `activation_pred` | float32 | sí | 1 (probability) | `[0, 1]` |
| `uncertainty` | float32 | sí | 1 (prob. std-dev) | `[0, 1]` |
| `source_quality` | float32 | sí | 1 (score) | `[0, 1]` |

Metadatos obligatorios (12, en schema metadata, todo `str`):
`schema_version="1.0"`, `dataset_version`, `model_version`, `run_id` (UUID),
`timestamp` (ISO8601 con zona), `spatial_reference`, `units` (JSON que define
los 7 campos medidos), `provenance`, `input_hashes` (JSON `sha256:…`),
`config_hash`, `forecast_origin` (YYYY-MM-DD o YYYYMM),
`forecast_horizon_months` (entero `> 0`).

## Vecino más cercano: el `forcing` diario del ABM (no es contraparte)

El único «forcing» de mal-core es **interno, diario y en memoria**:

- Python: `src/mal_core/abm/pool_hydrology.py` — `DailyForcing(rain_mm: float = 0.0, temp_c: float = 25.0)`,
  consumido por `advance_pool(prev, forcing)`.
- C++: `src/mal_core/abm/include/mal_abm_fast/pool_hydrology.hpp` —
  `struct DailyForcing { float rain_mm; float temp_c; float catchment_factor = 1.0f; float evap_scale = 1.0f; }`
  (31 hits de `DailyForcing` en total, incluidos tests y scoring D19).
  Ojo: Python y C++ **ya difieren entre sí** (2 campos vs 4); es una
  discrepancia interna de mal-core, fuera del alcance de INT-004.
- Se construye en `src/mal_core/abm/src/coordinator.cpp` desde el
  `ClimateEngine` (`rain_at`/`temp_at` por celda), que lee **NetCDF diario**
  CF-1.8 vía GDAL (`include/mal_abm_fast/climate.hpp`): variables
  `rainfall` (mm/day), `water_temp_c` (°C), `water_frac` ([0,1]), `ndvi`
  ([0,1]) y opcionales `salinity_ppt`, `permanent_water_mask`, `twi`,
  `k_capacity_mult`, `catchment_ratio`; lo produce en Python
  `src/mal_core/ingest/daily_nc.py`. Ese NC diario —no un Parquet
  mensual— es hoy el contrato de entrada climática del ABM.

### Diff campo a campo contra ese vecino (a título informativo)

| Contrato v1.0 (Parquet mensual) | ¿Contraparte en mal-core? | Veredicto |
|---|---|---|
| `member_id` int32 | — (ningún `member_id` en todo mal-core) | Sin contraparte: el ABM no tiene dimensión ensemble/miembro en sus inputs |
| `cell_id` string | Solo el comentario citado (`patch_id`→(r,c)); la celda del ABM es (fila, columna) de una rejilla | Sin contraparte: haría falta resolver string→parche vía `spatial_reference` |
| `month` int32 YYYYMM | — (el ABM avanza por día: `set_day(0..n_days-1)`, `time` del NC) | Sin contraparte: resolución temporal distinta (mes vs día) |
| `precip_mm` float32, mm/**month** | `rain_mm` float (mm/**day**) en `DailyForcing`; `rainfall` mm/day en el NC | **No intercambiables**: misma magnitud, unidad distinta por agregación. Pasar de mensual a diario exige una desagregación explícita (no existe en mal-core) |
| `temperature_c` float32, degC | `temp_c` float degC en `DailyForcing`; `water_temp_c` degC en el NC | Ambigüedad a resolver al consumir: ¿temperatura del aire o del agua? El NC usa temp. del agua; no mapear en silencio |
| `soil_moisture` float32, m3/m3 `[0,1]` | `water_frac` `[0,1]` en el NC (fracción de agua abierta) | **Semánticas distintas** (humedad volumétrica de suelo ≠ fracción de agua abierta): no equiparar |
| `water_persistence_days` int16 `[0,31]` | `PoolState.days_dry` / `days_since_fill` en `pool_hydrology` | Esas son variables de **estado** que el ABM calcula, no inputs de forcing |
| `activation_pred`, `uncertainty`, `source_quality` float32 `[0,1]` | — | Sin contraparte: son salidas del modelo climático de este repo, sin equivalente en mal-core |
| Metadatos (12 claves, `schema_version` incluido) | — (sin `schema_version` ni Parquet en todo mal-core) | Sin contraparte: el NC del ABM no versiona schema de contrato Parquet |

Conclusión del diff: no es «diff = 0» (no hay con qué comparar) ni un diff
de renombrados: es **ausencia de contraparte**, con dos magnitudes
equivalentes en nombre pero incompatibles en unidad/resolución
(precipitación mensual vs diaria) y una equivalencia falsa a evitar
(`soil_moisture` ≠ `water_frac`).

## Roundtrip en vivo (este repo; el lector de mal-core no existe)

Generado el 2026-12-15 con `write_forcing` (2 registros, uno con nodata
`None`) y releído con `read_forcing` + `pyarrow.parquet` sobre el fichero
real en `/tmp/opencode/int004/forcing_interannual.parquet`:

```text
written: /tmp/opencode/int004/forcing_interannual.parquet rows=2
schema.names=['member_id', 'cell_id', 'month', 'precip_mm', 'temperature_c', 'soil_moisture', 'water_persistence_days', 'activation_pred', 'uncertainty', 'source_quality']
  member_id: int32 nullable=False
  cell_id: string nullable=False
  month: int32 nullable=False
  precip_mm: float nullable=True
  temperature_c: float nullable=True
  soil_moisture: float nullable=True
  water_persistence_days: int16 nullable=True
  activation_pred: float nullable=True
  uncertainty: float nullable=True
  source_quality: float nullable=True
roundtrip read_forcing: OK rows=2 schema_version=1.0
nodata row2 precip_mm=None source_quality=None
metadata keys=['config_hash', 'dataset_version', 'forecast_horizon_months', 'forecast_origin', 'input_hashes', 'model_version', 'provenance', 'run_id', 'schema_version', 'spatial_reference', 'timestamp', 'units']
```

Con el lector de mal-core: **no aplicable** — no hay lector que importar ni
ejecutar (0 hits de `pyarrow`/`parquet`, sin dependencia declarada). Decirlo
es la evidencia; fingir una lectura cruzada sería inventar consumo.

## Propuesta concreta para mal-core (schema mínimo a adoptar)

Para que la próxima alineación sea un diff real, mal-core debería adoptar —
tal cual, sin renombrar — este mínimo (la adaptación a su ABM diario sería
una capa posterior y explícita, no parte del lector):

1. **Módulo lector**, p. ej. `src/mal_core/schemas/forcing_interannual.py`
   (o `src/mal_core/export/`), que declare las constantes del contrato
   v1.0 copiadas verbatim: `SCHEMA_VERSION = "1.0"`, los 10 `FIELD_NAMES`
   con tipos/nulabilidad de la tabla anterior y las 12
   `REQUIRED_METADATA_KEYS` con sus unidades (`mm/month`, `degC`, `m3/m3`,
   `days`, `1 (probability)`, …).
2. **Dependencia** `pyarrow` declarada en su `pyproject.toml` (hoy ausente).
3. **Función lectora** `read_forcing_interannual(path)` que rechace con
   error claro: `schema_version != "1.0"` (un `2.0` no se lee a ciegas),
   schema distinto en nombre/tipo/orden/nulabilidad, falta cualquier clave
   de metadatos, clave `(member_id, cell_id, month)` duplicada, valores
   fuera de rango, y `NaN`/`inf` (nodata = `null`/`None`, nunca NaN).
4. **Tests en mal-core**: roundtrip con un Parquet fixture producido por
   `write_forcing` de este repo (incluida fila con nodata), más los
   rechazos del punto anterior (versión desconocida, columna extra,
   metadatos ausentes).
5. **Capa de adaptación separada del lector** (explícita, con tests
   propios) antes de tocar el ABM: `precip_mm` mensual → serie diaria para
   `DailyForcing.rain_mm`/`rainfall` (desagregación documentada, no un
   renombrado); decisión registrada sobre `temperature_c` (aire vs
   `water_temp_c` del NC); `soil_moisture` **no** se mapea a `water_frac`;
   `member_id` → escenario/semilla del rollout; `cell_id` (string) →
   parche y (fila, columna) según `spatial_reference`; `month` YYYYMM →
   línea temporal de días del motor. Hasta que esa capa exista, el ABM
   sigue alimentándose del NC diario (`ingest/daily_nc.py` →
   `climate.hpp`), y así debe seguir declarándose.

## Cambios hechos en este repo (INT-004)

- **Nuevo:** este fichero, `docs/references/18-int004-alineacion.md`.
- **Actualizado:** §«Estado de alineación» de `docs/integration_contract.md`
  (pasa de «pendiente» a «re-verificado el 2026-12-15: ausencia + propuesta
  en la referencia 18»; sin cambio de contrato ni de versión).
- **Sin cambios necesarios:** `mal_data_climate/export/forcing.py` y
  `tests/test_forcing_export.py` — no hay contraparte a la que adaptar el
  exportador, y el roundtrip v1.0 ya está cubierto por la suite existente.
  Añadir un test que ponga mal-core en el `sys.path` sería frágil (ruta
  entre repos) y no probaría contrato alguno.

## Cómo re-ejecutar la alineación cuando mal-core tenga lector

1. Repetir la evidencia de búsqueda de arriba (mismos patrones) en
   `../mal-core`.
2. Si aparece schema/lector: diff campo a campo (nombre, tipo Parquet,
   nulabilidad, unidad, rango) y contra las 12 claves de metadatos contra
   la tabla v1.0; generar un Parquet con `write_forcing` y leerlo con el
   lector de mal-core sin modificar su árbol.
3. Si el diff no es cero: o se adapta el exportador (con bump de
   `schema_version` según la política de `docs/integration_contract.md`)
   o el diff queda documentado como propuesta — nunca se absorbe en
   silencio.
