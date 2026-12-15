Feature: Calibración hidrológica contra proxy mensual GSW con suelo y ET0 reales

  Scenario: S1 — SoilGrids 2.0 real descargado (VRT isric.org sin clave), agregado a las 63 celdas 0,05° del AOI Kumasi con sha256 y medias reportados (arcilla/limo/arena/SOC/bdod), celda sin suelo documentada
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then SoilGrids 2.0 real descargado (VRT isric.org sin clave), agregado a las 63 celdas 0,05° del AOI Kumasi con sha256 y medias reportados (arcilla/limo/arena/SOC/bdod), celda sin suelo documentada

  Scenario: S2 — ET0 FAO-56 calculada desde forcing ERA5/Open-Meteo real etiquetada como calculada (sin claim de producto MOD16/GLEAM ni validación FLUXNET)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then ET0 FAO-56 calculada desde forcing ERA5/Open-Meteo real etiquetada como calculada (sin claim de producto MOD16/GLEAM ni validación FLUXNET)

  Scenario: S3 — GSW MonthlyHistory 2020 real descargado (12 meses, hashes por mes) con faltantes declarados y celda estacional representante identificada con criterio
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then GSW MonthlyHistory 2020 real descargado (12 meses, hashes por mes) con faltantes declarados y celda estacional representante identificada con criterio

  Scenario: S4 — Calibración por rejilla (1 parámetro) contra el proxy mensual ejecutada y reportada tal cual (RMSE 65,7d primaria, 23,5d extendida, bias, Monte Carlo con percentiles)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Calibración por rejilla (1 parámetro) contra el proxy mensual ejecutada y reportada tal cual (RMSE 65,7d primaria, 23,5d extendida, bias, Monte Carlo con percentiles)

  Scenario: S5 — Documentación de assumptions/limitaciones y procedencia completa en docs/references/07-hidrologia.md y 07-hidrologia-datos.json, sin vender el proxy como validación diaria
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Documentación de assumptions/limitaciones y procedencia completa en docs/references/07-hidrologia.md y 07-hidrologia-datos.json, sin vender el proxy como validación diaria
