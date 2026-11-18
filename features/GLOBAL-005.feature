Feature: Pool incremental de la matriz de transicion por bioma

  Scenario: S1 — Cada celda-mes-anio-ENSI visitada se anade al pool con su bioma y no se pierde al reiniciar
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Cada celda-mes-anio-ENSI visitada se anade al pool con su bioma y no se pierde al reiniciar

  Scenario: S2 — La matriz se re-estima a partir del pool completo y el resultado es reproducible dado el pool
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then La matriz se re-estima a partir del pool completo y el resultado es reproducible dado el pool

  Scenario: S3 — La estimacion por celda no se intenta (queda constancia del motivo: muestras insuficientes) y se usa el prior de bioma con efecto local
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then La estimacion por celda no se intenta (queda constancia del motivo: muestras insuficientes) y se usa el prior de bioma con efecto local

  Scenario: S4 — El skill de la matriz se reporta por bioma, no solo en promedio
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El skill de la matriz se reporta por bioma, no solo en promedio
