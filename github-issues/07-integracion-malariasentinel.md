# Contrato de Integración con MalariaSentinel — Forcing Interanual

**Prioridad:** Alta | **Etiquetas:** `integración`, `malariasentinel`, `contrato`, `export`

## Contexto
Repositorio principal: https://github.com/ANFAIA/MalariaSentinel

**Reglas:**
- Mantener mal-data-climate como productor independiente
- NO dependencias circulares
- NO duplicar lógica epidemiológica (pertenece a mal-core)

## Artefacto Principal: `forcing_interannual.parquet`

### Campos Propuestos
| Campo | Tipo | Descripción |
|-------|------|-------------|
| member_id | int | Identificador de trayectoria Monte Carlo |
| cell_id | string | Identificador espacial (H3, quadkey, o lat/lon hash) |
| month | int (YYYYMM) | Periodo temporal |
| precip_mm | float32 | Precipitación |
| temperature_c | float32 | Temperatura |
| soil_moisture | float32 | Humedad del suelo (m³/m³) |
| water_persistence_days | int16 | Persistencia estimada del agua |
| activation_pred | float32 | Probabilidad de activación (0-1) |
| uncertainty | float32 | Incertidumbre (std o intervalo) |
| source_quality | float32 | Calidad de las fuentes (0-1) |

### Metadatos Obligatorios (atributos del Parquet)
```
schema_version: "1.0"
dataset_version: "v2026.12"
model_version: "markov-hmm-v3"
run_id: "uuid-v4"
timestamp: "ISO8601"
spatial_reference: "EPSG:4326 / H3 res 8"
units: "ver campos arriba"
provenance: "CHIRPS+ERA5+ENSO+DEM+GSW+SoilGrids"
input_hashes: "sha256:..."
config_hash: "sha256:..."
forecast_origin: "2026-01-01"
forecast_horizon_months: 24
```

## Responsabilidades
| mal-data-climate | mal-core |
|------------------|----------|
| Adquisición | Simulación epidemiológica |
| Limpieza | Motor ABM |
| Armonización | Dinámica de transmisión |
| Variables climáticas | Modelado de poblaciones |
| Variables hidrológicas | Integración ambiental |
| Modelos climáticos | Evaluación epidemiológica |
| Simulación probabilística | |
| Incertidumbre | |
| Exportación | |

## Acciones Requeridas
1. Revisar contratos existentes en MalariaSentinel (`mal-core/schemas/`)
2. Alinear nombres y tipos de campos
3. Implementar exportador `mal_data_climate/export/forcing.py`
3. Tests de compatibilidad: leer parquet generado desde mal-core
4. Versionar contrato (semver)
5. Documentar breaking changes

## Criterios de Aceptación
- [ ] Contrato revisado y acordado con equipo MalariaSentinel
- [ ] Exportador genera parquet válido con todos los metadatos
- [ ] mal-core puede leer el parquet sin errores
- [ ] Tests de integración pasando en CI
- [ ] Documentación de contrato en `docs/integration_contract.md`

## Referencias
- Auditoría técnica §5
- MalariaSentinel/mal-core/schemas/