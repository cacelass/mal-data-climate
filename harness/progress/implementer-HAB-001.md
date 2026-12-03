# implementer · HAB-001

- **Fecha:** 2026-12-03
- **Veredicto:** ok

HAB-001: contrato de consulta de hábitat.

Nuevo modulo mal_data_climate/habitat/query.py: HabitatQuery con query (Sigmoid P(charco) desde lluvia antecedente), query_batch, cache idempotente por (nodo, mes), compare_with_abm, cache_size_bytes/GB. HabitatResponse dataclass con nodo, fecha, prob_charco, profundidad_mm, area_m2, duracion_dias, confianza, procedencia.

tests/test_habitat_query.py: 11 tests (basic, seco vs humedo, cache, idempotent, batch, compare abm wins/loses, cache size, serialization, main_demo, string date).

Suite: 388 passed, 30 skipped. Cobertura 84%. Lint y typecheck verdes.
