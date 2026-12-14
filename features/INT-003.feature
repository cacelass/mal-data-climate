Feature: Contrato forcing_interannual.parquet v1.0 para MalariaSentinel/mal-core

  Scenario: S1 — Contrato revisado y alineado con mal-core/schemas de MalariaSentinel
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Contrato revisado y alineado con mal-core/schemas de MalariaSentinel

  Scenario: S2 — Exportador implementado (mal_data_climate/export/forcing.py)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Exportador implementado (mal_data_climate/export/forcing.py)

  Scenario: S3 — Campos: member_id, cell_id, month, precip_mm, temperature_c, soil_moisture, water_persistence_days, activation_pred, uncertainty, source_quality
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Campos: member_id, cell_id, month, precip_mm, temperature_c, soil_moisture, water_persistence_days, activation_pred, uncertainty, source_quality

  Scenario: S4 — Metadatos Parquet: schema_version, dataset_version, model_version, run_id, timestamp, spatial_reference, units, provenance, input_hashes, config_hash, forecast_origin, forecast_horizon_months
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Metadatos Parquet: schema_version, dataset_version, model_version, run_id, timestamp, spatial_reference, units, provenance, input_hashes, config_hash, forecast_origin, forecast_horizon_months

  Scenario: S5 — Tests de integración: el parquet generado se relee y valida sin errores
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Tests de integración: el parquet generado se relee y valida sin errores

  Scenario: S6 — Documentación en docs/integration_contract.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Documentación en docs/integration_contract.md
