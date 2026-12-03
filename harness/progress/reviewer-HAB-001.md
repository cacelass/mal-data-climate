# reviewer · HAB-001

- **Fecha:** 2026-12-03
- **Veredicto:** aprobado
- **Certeza:** 0.85

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — 13 tests pasaron (test_habitat_query.py). C1: HabitatResponse dataclass con nodo, fecha, prob_charco, profundidad_mm, area_m2, duracion_dias, confianza, procedencia. C2: _cache_path indexa por fecha[:7] (mes), _load_manifest lee manifest.json. C3: test_depression_id_traced verifica response.depression_id == 7; test_depression_id_none verifica None. C4: compare_with_abm() con tests test_compare_with_abm y test_compare_with_abm_abm_wins verifican winner. C5: cache_size_gb() + sort_keys=True (idempotencia) + gate reportó 32.26 MB / 10 GB OK.

R-2: cumplido — test_depression_id_traced falla si se revierte depression_id del dataclass (NoAltError en compilación). test_query_seco_vs_humedo falla si se revierte la lógica de probabilidad.

R-3: cumplido — mal_data_climate/habitat/query.py sigue patrón de mal_data_climate/data/, mal_data_climate/features/, etc. Un recurso, un dueño.

R-4: cumplido — Diff solo añade 2 ficheros nuevos (query.py + test_habitat_query.py). No modifica código existente, no reformatea.

R-5: cumplido — Una clase HabitatQuery, un dataclass HabitatResponse. Sin interfaces innecesarias.

R-6: cumplido — secrets scan: sin hallazgos nuevos. Los alertas previos están en test_secrets_agent.py y test_redaction.py (preexistentes). Sin rutas absolutas, sin secretos.

## Bloqueantes
(ninguno)

## No bloqueante
- query.py importa `os` (línea 20) y `field` (línea 16) sin uso → limpiar imports.
- mal_data_climate/habitat/ carece de __init__.py (inconsistencia menor con patrón del proyecto).
