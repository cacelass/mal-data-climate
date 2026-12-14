Feature: Modelo hidrológico ejecutable listo para calibrar con datos reales

  Scenario: S1 — Balance diario dW=P-ET-I-Q con cierre exacto verificado por test
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Balance diario dW=P-ET-I-Q con cierre exacto verificado por test

  Scenario: S2 — ET (PM/Hargreaves/et_mm), infiltración Green-Ampt y escorrentía SCS-CN implementados con parámetros de suelo alineables a SoilGrids
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then ET (PM/Hargreaves/et_mm), infiltración Green-Ampt y escorrentía SCS-CN implementados con parámetros de suelo alineables a SoilGrids

  Scenario: S3 — Persistencia y activación computadas
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Persistencia y activación computadas

  Scenario: S4 — calibración por rejilla determinista contra observaciones aportadas por el llamador
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then calibración por rejilla determinista contra observaciones aportadas por el llamador

  Scenario: S5 — Monte Carlo de incertidumbre (parámetros + forcing) con percentiles y semilla
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Monte Carlo de incertidumbre (parámetros + forcing) con percentiles y semilla

  Scenario: S6 — Fixture sintética etiquetada como tal en código, demo y docs/references/07-hidrologia.md (nunca presentada como validación real)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Fixture sintética etiquetada como tal en código, demo y docs/references/07-hidrologia.md (nunca presentada como validación real)

  Scenario: S7 — Checklist honesto de datos reales pendientes (SoilGrids, ET producto, persistencia observada)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Checklist honesto de datos reales pendientes (SoilGrids, ET producto, persistencia observada)
