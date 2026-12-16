Feature: Alineación en vivo del contrato forcing_interannual con mal-core

  Scenario: S1 — Schema diff entre el parquet v1.0 y lo que mal-core espera/consume = 0 o diff documentado y resuelto con bump de versión del contrato
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Schema diff entre el parquet v1.0 y lo que mal-core espera/consume = 0 o diff documentado y resuelto con bump de versión del contrato

  Scenario: S2 — Roundtrip de integración: mal-core (o un lector suyo real) lee el parquet generado sin errores
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Roundtrip de integración: mal-core (o un lector suyo real) lee el parquet generado sin errores

  Scenario: S3 — Contrato actualizado en docs/integration_contract.md con la versión alineada
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Contrato actualizado en docs/integration_contract.md con la versión alineada
