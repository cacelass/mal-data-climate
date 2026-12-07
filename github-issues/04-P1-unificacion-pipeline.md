# P1: Unificación del Pipeline Principal

**Prioridad:** Alta | **Etiquetas:** `P1`, `arquitectura`, `pipeline`, `refactor`

## Problema
El `main.py` actual conserva un pipeline genérico de clasificación (PCA, UMAP, KNN, RF, XGBoost, LightGBM) que **no representa el objetivo científico** del repositorio. Hay código experimental mezclado con arquitectura de producción.

## Arquitectura Objetivo
```
mal-data-climate/
├── download/
│   ├── chirps/
│   ├── era5/
│   ├── enso/
│   ├── dem/
│   ├── gsw/
│   └── soilgrids/
├── ingest/
│   ├── validation/
│   ├── harmonization/
│   └── spatial_alignment/
├── features/
│   ├── climate_features/
│   ├── terrain_features/
│   ├── hydrological_features/
│   └── temporal_features/
├── models/
│   ├── markov/
│   ├── hmm/
│   ├── hybrid/
│   └── monte_carlo/
├── evaluation/
│   ├── walk_forward/
│   ├── spatial_cv/
│   ├── calibration/
│   └── skill_gate/
├── export/
│   └── forcing_interannual/
└── tests/
```

## Acciones Requeridas
1. Inventariar todos los módulos existentes (`find . -name "*.py" | head -100`)
2. Clasificar cada módulo: **PRODUCCIÓN** / **EXPERIMENTAL** / **DEPRECADO** / **TEST**
3. Identificar código experimental que ya no se usa (pipeline genérico en main.py)
4. Separar experimentos genéricos de arquitectura de producción
5. Crear un único pipeline principal (`mal_data_climate/pipeline.py` o similar)
6. Evitar duplicación de lógica
7. Mantener compatibilidad con módulos existentes
8. Añadir tests de regresión para cada componente crítico
9. Documentar API pública de cada módulo

## Migración Incremental (NO reorganizar destructivamente)
- Fase 1: Inventario + clasificación
- Fase 2: Crear estructura objetivo vacía
- Fase 3: Migrar módulos uno a uno con tests
- Fase 4: Deprecar main.py genérico
- Fase 5: Pipeline único con CLI clara

## Criterios de Aceptación
- [ ] Inventario completo en `docs/inventory_modules.md`
- [ ] Estructura objetivo creada
- [ ] Pipeline único funcional: `python -m mal_data_climate.pipeline --help`
- [ ] main.py genérico deprecado (movido a `examples/` o eliminado)
- [ ] Tests de regresión pasando
- [ ] Documentación de API actualizada

## Referencias
- Auditoría técnica §4.P1
- Roadmap Fase 4