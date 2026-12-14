Feature: Catálogo único de datasets: config/datasets.yaml + validador contratos

  Scenario: S1 — config/datasets.yaml completo con todos los datasets (CHIRPS, ERA5, ENSO, DEM, GSW, SoilGrids)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then config/datasets.yaml completo con todos los datasets (CHIRPS, ERA5, ENSO, DEM, GSW, SoilGrids)

  Scenario: S2 — Esquema por dataset: nombre, proveedor, versión, resolución, cobertura, unidades, CRS, licencia, URL, método, estados, hash, consumidores
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Esquema por dataset: nombre, proveedor, versión, resolución, cobertura, unidades, CRS, licencia, URL, método, estados, hash, consumidores

  Scenario: S3 — Validador de contratos implementado (mal_data_climate/validation/dataset_contracts.py)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Validador de contratos implementado (mal_data_climate/validation/dataset_contracts.py)

  Scenario: S4 — Pipeline falla temprano si contrato no se cumple
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Pipeline falla temprano si contrato no se cumple

  Scenario: S5 — Documentación auto-generada desde catálogo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Documentación auto-generada desde catálogo

  Scenario: S6 — Hashes verificables para reproducibilidad
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Hashes verificables para reproducibilidad
