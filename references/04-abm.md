# Contrato del ABM (mal_core.abm)
**Generado:** 2026-10-30T09:10:19.226911+00:00

## Comando
```bash
malariasim abm
```

CLI11 con 50+ flags. Cada flag tiene un tipo (str, int, float, bool)
y una descripcion corta.

## Flags
| Flag | Tipo | Default | Ayuda |
|------|------|---------|-------|
| `aoi` | str | `` | Area of interest slug (e.g. "ghana") |
| `year` | int | `` | Simulation year (default: 2024) |
| `month` | int | `` | Simulation month, 1-indexed (default: 1) |
| `seed` | int | `` | RNG seed (default: 42) |
| `days` | int | `` | Number of simulation days, max 731 (default: 30) |
| `n_rollouts` | int | `` | Number of parallel rollouts (default: 1) |
| `snapshot_every` | int | `` | Write intermediate *_dayNNN.tif every N days (default: 7) |
| `output` | str | `` | Output directory for COG + sidecar |
| `timeout` | int | `` | Subprocess timeout in seconds (default: 600) |
| `worktree` | str | `` | Optional path to gawt worktree root |
| `verbose` | bool | `` | Enable verbose output |
| `help` | bool | `` | Show this help message |
| `version` | bool | `` | Show version |

## Manifest de AOI
El manifest de AOI vive en `data/<aoi>/manifest.json` y referencia:
- `env`: variables de entorno
- `habitat`: configuracion de habitat
- `hosts`: lista de hosts (vector humano)
- `mobility`: configuracion de movilidad

## Salida
- **COG:** COG (Cloud Optimized GeoTIFF) (`.tif`)
- **Sidecar:** JSON
  - Claves requeridas: contract_version, generator_version, abm_params_hash

## Resolucion del binario
El wrapper busca el binario en este orden:
1. `bin/mal_abm_fast_<platform>`
2. `build/src/mal_abm_fast`

## Pitfall: binario obsoleto
> wrapper.py prefiere bin/mal_abm_fast_<platform> sobre build/src/mal_abm_fast. Tras compilar, hay que copiar el binario al directorio bin/ o se corre el viejo en silencio.

### Comando para evitar el pitfall
```bash
# Verificar que el binario en bin/ es el mas reciente
ls -la bin/mal_abm_fast_* build/src/mal_abm_fast
# Si build/ es mas reciente, copiar:
cp build/src/mal_abm_fast bin/mal_abm_fast_$(uname -s | tr '[:upper:]' '[:lower:]')
```
