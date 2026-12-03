Feature: Degradación elegante por bioma con kill switch

  Scenario: S1 — Gate CRPS por bioma implementado (pre-registrado antes de entrenar)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Gate CRPS por bioma implementado (pre-registrado antes de entrenar)

  Scenario: S2 — Bioma que falla gate → muestra 'climatología únicamente'
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Bioma que falla gate → muestra 'climatología únicamente'

  Scenario: S3 — Mapa declara skill real por región (no miente)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Mapa declara skill real por región (no miente)

  Scenario: S4 — Kill switch implementado (patrón edgebet degraded_zones)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Kill switch implementado (patrón edgebet degraded_zones)
