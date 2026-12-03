Feature: El ABM pregunta si en un nodo se forma charco; respondemos con evidencia

  Scenario: S1 — Contrato de consulta documentado y versionado: (nodo, fecha, lluvia antecedente) devuelve P(charco), profundidad, area, duracion, confianza y procedencia
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Contrato de consulta documentado y versionado: (nodo, fecha, lluvia antecedente) devuelve P(charco), profundidad, area, duracion, confianza y procedencia

  Scenario: S2 — La respuesta se precomputa por ventana y mes y llega al ABM por el manifest de AOI, sin red en el bucle
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then La respuesta se precomputa por ventana y mes y llega al ABM por el manifest de AOI, sin red en el bucle

  Scenario: S3 — Cada respuesta es trazable a la depresion y a la lluvia que la justifican, y reproducible bit a bit
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Cada respuesta es trazable a la depresion y a la lluvia que la justifican, y reproducible bit a bit

  Scenario: S4 — Se compara con la logica de habitat del ABM (habitat_engine, pool_hydrology) y se documenta quien manda en cada caso
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Se compara con la logica de habitat del ABM (habitat_engine, pool_hydrology) y se documenta quien manda en cada caso

  Scenario: S5 — La cache por (nodo, mes) es idempotente y el total no supera el tope de 10 GB
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then La cache por (nodo, mes) es idempotente y el total no supera el tope de 10 GB
