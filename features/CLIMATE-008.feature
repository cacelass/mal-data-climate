Feature: Filtro de partículas: pronóstico auto-correctivo mensual

  Scenario: S1 — Miembros MC completos guardados (no solo percentiles)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Miembros MC completos guardados (no solo percentiles)

  Scenario: S2 — Re-weighting mensual con CHIRPS observado implementado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Re-weighting mensual con CHIRPS observado implementado

  Scenario: S3 — Peso de cada miembro proporcional a log-likelihood del mes observado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Peso de cada miembro proporcional a log-likelihood del mes observado

  Scenario: S4 — Primeros 12-18 meses se corrigen con observación real
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Primeros 12-18 meses se corrigen con observación real

  Scenario: S5 — Producto dinámico: PDF actualizable mensualmente
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Producto dinámico: PDF actualizable mensualmente
