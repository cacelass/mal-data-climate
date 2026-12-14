Feature: Piloto con 2-3 zonas y presupuesto de disco explicito

  Scenario: S1 — 2-3 zonas elegidas con criterio explicito y justificado (bioma, regimen de lluvia, transmision)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then 2-3 zonas elegidas con criterio explicito y justificado (bioma, regimen de lluvia, transmision)

  Scenario: S2 — Presupuesto de disco declarado por zona y total, y verificado con du al final del piloto
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Presupuesto de disco declarado por zona y total, y verificado con du al final del piloto

  Scenario: S3 — El bucle completo corre de punta a punta en cada zona y se reportan GB, horas, nodos y peticiones
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El bucle completo corre de punta a punta en cada zona y se reportan GB, horas, nodos y peticiones

  Scenario: S4 — La cache cruda se purga al terminar y el derivado queda por debajo del presupuesto
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then La cache cruda se purga al terminar y el derivado queda por debajo del presupuesto

  Scenario: S5 — Veredicto go/no-go documentado sobre si el estudio cabe en 20 GB
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Veredicto go/no-go documentado sobre si el estudio cabe en 20 GB
