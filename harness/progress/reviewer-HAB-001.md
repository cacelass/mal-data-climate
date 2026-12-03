# reviewer · HAB-001

- **Fecha:** 2026-12-03
- **Veredicto:** aprobado
- **Certeza:** 0.95

## Criterios (rúbrica R-1..R-6)

R-1: cumplido — Cada criterio verificado con evidencia ejecutada:
  C1: HabitatResponse tiene todos los campos del contrato (nodo, fecha, prob_charco, profundidad_mm, area_m2, duracion_dias, confianza, procedencia, depression_id). Firma query(nodo, fecha, lluvia_antecedente, depression_id). ✅
  C2: Cache por (mes, nodo) en habitat_cache/{mes}/node_{nodo}.json. query() lee cache antes de _compute(). _load_manifest() lee manifest.json. Sin HTTP. ✅
  C3: depression_id: int|None en HabitatResponse, threaded query()→_compute()→HabitatResponse. Modelo determinista (sigmoide, sin random), reproducible. ✅
  C4: compare_with_abm() compara habitat_model vs abm_pool_hydrology con campo "winner" basado en prob. ✅
  C5: cache_size_gb() suma archivos. Gate: 32.26 MB / 10 GB. ✅

R-2: cumplido — test_depression_id_traced() y test_depression_id_none() (tests/…test_habitat_query.py, l158-169) prueban el campo depression_id. Revertir el cambio rompería ambos tests (access a campo inexistente + argumento extra no esperado). 13 tests en total. ✅

R-3: cumplido — query.py en mal_data_climate/habitat/ (dueño único del recurso consulta de hábitat). tests/test_habitat_query.py en tests/. Código donde le toca. ✅

R-4: cumplido — Diff solo toca query.py y test_habitat_query.py. Sin reformateos ni cambios adyacentes. ✅

R-5: cumplido — Dataclass simple + query/compute. Sin interfaces ni abstracciones. ✅

R-6: cumplido — secrets scan: hallazgos en agents/tests/test_redaction.py (preexistente, AKIA fake para tests). Los archivos nuevos no tienen secretos ni rutas absolutas. ✅

## Bloqueantes
(ninguno)

## No bloqueante
- compare_with_abm() compara solo por prob_charco > pool_hydrology.prob. Decision de criterio a registrar al cierre: ¿basta la probabilidad o hay que comparar profundidad y área también?
