Feature: Escenarios what-if de calentamiento

  Scenario: S1 — Gancho de escenario implementado en la cadena de cálculo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Gancho de escenario implementado en la cadena de cálculo

  Scenario: S2 — Escenario '+0.5°C adicional' genera trayectorias MC consistentes
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Escenario '+0.5°C adicional' genera trayectorias MC consistentes

  Scenario: S3 — Escenario 'año Niño con doble frecuencia' implementado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Escenario 'año Niño con doble frecuencia' implementado

  Scenario: S4 — Output: comparativa de escenarios (trayectorias + estadísticas)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Output: comparativa de escenarios (trayectorias + estadísticas)
