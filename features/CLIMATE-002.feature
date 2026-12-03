Feature: Pooling jerárquico de matrices de transición por bioma

  Scenario: S1 — Las matrices de transición se estiman a nivel de bioma (no de celda individual)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Las matrices de transición se estiman a nivel de bioma (no de celda individual)

  Scenario: S2 — Se aplica corrección celda estilo-Maher (λ = exp(μ + efecto_bioma + efecto_celda))
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Se aplica corrección celda estilo-Maher (λ = exp(μ + efecto_bioma + efecto_celda))

  Scenario: S3 — El pooling usa shrinkage por bioma con efecto celda
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El pooling usa shrinkage por bioma con efecto celda

  Scenario: S4 — Documentación en docs/knowledge/matematicas/1982_MAHES_POISSON_MODEL.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Documentación en docs/knowledge/matematicas/1982_MAHES_POISSON_MODEL.md
