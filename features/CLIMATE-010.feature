Feature: Índice de prioridad de depresiones

  Scenario: S1 — Inventario estático de depresiones (DEM 30m) disponible
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Inventario estático de depresiones (DEM 30m) disponible

  Scenario: S2 — Activación climatológica histórica calculada por depresión
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Activación climatológica histórica calculada por depresión

  Scenario: S3 — Ranking 'top-N depresiones hotspot' generado por región
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Ranking 'top-N depresiones hotspot' generado por región

  Scenario: S4 — Output: CSV/Parquet con depresión_id, región, índice_prioridad, prob_activación_histórica
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Output: CSV/Parquet con depresión_id, región, índice_prioridad, prob_activación_histórica

  Scenario: S5 — Producto usable inmediatamente (sin esperar proyección)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Producto usable inmediatamente (sin esperar proyección)
