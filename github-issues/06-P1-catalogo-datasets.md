# P1: Catálogo Único de Datasets — Contrato Centralizado

**Prioridad:** Alta | **Etiquetas:** `P1`, `datos`, `catálogo`, `contratos`, `trazabilidad`

## Problema
Discrepancias documentales entre README, objetivos y estado de integración:
- CHIRPS diario: coberturas temporales distintas documentadas
- ERA5: aparece como fuente contemplada, pero descargas requieren credenciales
- DEM: estrategias de adquisición y fallback distintas
- GSW: componentes de adquisición y carga, pero calibración pendiente

## Solución: Catálogo Centralizado (`data/catalog.yaml` o `config/datasets.yaml`)

Cada dataset registra:
```yaml
chirps_daily:
  nombre: "CHIRPS Daily"
  proveedor: "UCSB Climate Hazards Center"
  producto: "CHIRPS v2.0 daily"
  version: "2.0"
  resolucion_espacial: "0.05 deg (~5 km)"
  resolucion_temporal: "daily"
  cobertura_geografica: "50°S-50°N, 180°W-180°E"
  cobertura_temporal: "1981-present"
  unidades: "mm/day"
  crs: "EPSG:4326"
  nodata: -9999
  licencia: "CC-BY-4.0"
  url_oficial: "https://data.chc.ucsb.edu/products/CHIRPS-2.0/"
  metodo_adquisicion: "HTTP range requests (COG) / FTP"
  estado_descarga: "implementado"
  estado_validacion: "pendiente"
  fecha_actualizacion: "2026-12-05"
  hash: "sha256:..."
  consumidores_internos: ["features/climate", "models/markov"]
```

## Acciones Requeridas
1. Crear `config/datasets.yaml` con todos los datasets
2. Implementar validador de contratos (`mal_data_climate/validation/dataset_contracts.py`)
3. Sistema debe comprobar contratos **antes** de iniciar entrenamiento
3. Integrar con manifiestos de descarga existentes
4. Añadir metadatos de procedencia a cada archivo descargado
5. Versionar catálogo con el código (git)

## Criterios de Aceptación
- [ ] `config/datasets.yaml` completo y versionado
- [ ] Validador de contratos implementado y testeado
- [ ] Pipeline falla temprano si contrato no se cumple
- [ ] Documentación auto-generada desde catálogo
- [ ] Hashes verificables para reproducibilidad

## Referencias
- Auditoría técnica §4.P1
- Roadmap Fase 4