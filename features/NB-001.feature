Feature: Notebooks del sistema completo, solo cuando la infraestructura este cerrada

  Scenario: S1 — Los notebooks se escriben despues de que GLOBAL-008, GLOBAL-013, INT-001, BM-004 y HAB-001 esten done
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Los notebooks se escriben despues de que GLOBAL-008, GLOBAL-013, INT-001, BM-004 y HAB-001 esten done

  Scenario: S2 — Un notebook por pregunta (datos, charcos y bucle pregunta-respuesta del ABM), cada uno con su conclusion escrita y no solo graficos
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Un notebook por pregunta (datos, charcos y bucle pregunta-respuesta del ABM), cada uno con su conclusion escrita y no solo graficos

  Scenario: S3 — Se ejecutan de punta a punta sin rutas absolutas y sin superar los 10 GB
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Se ejecutan de punta a punta sin rutas absolutas y sin superar los 10 GB

  Scenario: S4 — Las salidas quedan guardadas en el notebook y son verificables sin reejecutar lo ya cacheado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Las salidas quedan guardadas en el notebook y son verificables sin reejecutar lo ya cacheado

  Scenario: S5 — El hallazgo de cada notebook queda referenciado en references/ con su numero
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El hallazgo de cada notebook queda referenciado en references/ con su numero
