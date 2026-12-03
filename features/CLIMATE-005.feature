Feature: Markov de orden 2 para captura de rachas

  Scenario: S1 — Markov de orden 2 implementado (transición depende de estado_t y estado_{t-1})
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Markov de orden 2 implementado (transición depende de estado_t y estado_{t-1})

  Scenario: S2 — Captura de rachas húmeda/seca validada OOS
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Captura de rachas húmeda/seca validada OOS

  Scenario: S3 — Comparación con distribución de longitudes de racha (Geometric/NegBinomial)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Comparación con distribución de longitudes de racha (Geometric/NegBinomial)

  Scenario: S4 — Umbral biológico 7-14 días verificado como output del modelo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Umbral biológico 7-14 días verificado como output del modelo
