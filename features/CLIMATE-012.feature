Feature: GEV en máximos de racha húmeda

  Scenario: S1 — GEV ajustado a máximos anuales de racha húmeda (por celda)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then GEV ajustado a máximos anuales de racha húmeda (por celda)

  Scenario: S2 — Parámetros GEV estimados (shape, scale, location) con IC
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Parámetros GEV estimados (shape, scale, location) con IC

  Scenario: S3 — 'Peor mes de los próximos 2 años' calculable por celda
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then 'Peor mes de los próximos 2 años' calculable por celda

  Scenario: S4 — P(racha ≥ 14 días) calculable vía GPD (peaks-over-threshold)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then P(racha ≥ 14 días) calculable vía GPD (peaks-over-threshold)

  Scenario: S5 — Extremos reportados por bioma × estación
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Extremos reportados por bioma × estación
