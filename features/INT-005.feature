Feature: Verificación documental de alineación con mal-core: ausencia, diff y propuesta

  Scenario: S1 — Evidencia reproducible de búsqueda en mal-core (171 ficheros, 0 hits de forcing_interannual/parquet/pyarrow) registrada en docs/references/18-int004-alineacion.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Evidencia reproducible de búsqueda en mal-core (171 ficheros, 0 hits de forcing_interannual/parquet/pyarrow) registrada en docs/references/18-int004-alineacion.md

  Scenario: S2 — Diff campo a campo documentado contra DailyForcing (precip_mm mensual vs rain_mm diario, soil_moisture vs water_frac, temperature_c ambiguo, member_id/metadatos sin equivalente)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Diff campo a campo documentado contra DailyForcing (precip_mm mensual vs rain_mm diario, soil_moisture vs water_frac, temperature_c ambiguo, member_id/metadatos sin equivalente)

  Scenario: S3 — Propuesta concreta de adopción para mal-core (módulo schemas/forcing_interannual.py, dependencia pyarrow, lector que rechaza version distinta de 1.0/duplicados/NaN, tests)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Propuesta concreta de adopción para mal-core (módulo schemas/forcing_interannual.py, dependencia pyarrow, lector que rechaza version distinta de 1.0/duplicados/NaN, tests)

  Scenario: S4 — docs/integration_contract.md actualizado reflejando el estado verificado 2026-12-15 y apuntando a la referencia 18
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then docs/integration_contract.md actualizado reflejando el estado verificado 2026-12-15 y apuntando a la referencia 18

  Scenario: S5 — Roundtrip propio write_forcing/read_forcing verde (tests/test_forcing_export.py) sin afirmar consumo en mal-core
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Roundtrip propio write_forcing/read_forcing verde (tests/test_forcing_export.py) sin afirmar consumo en mal-core
