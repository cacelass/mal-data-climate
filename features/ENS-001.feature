Feature: Predicciones 24m con incertidumbre ENSO: escenarios + propagación

  Scenario: S1 — Modelo de transición fases ENSO implementado y validado históricamente
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Modelo de transición fases ENSO implementado y validado históricamente

  Scenario: S2 — Generación de N escenarios ENSO (Niño, Niña, Neutral) con probabilidades
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Generación de N escenarios ENSO (Niño, Niña, Neutral) con probabilidades

  Scenario: S3 — Propagación a variables climáticas con coherencia espacial (ensemble de ensembles)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Propagación a variables climáticas con coherencia espacial (ensemble de ensembles)

  Scenario: S4 — Evaluación por horizonte: meteorológico (1-3m), estacional (3-12m), proyección (12-24m)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Evaluación por horizonte: meteorológico (1-3m), estacional (3-12m), proyección (12-24m)

  Scenario: S5 — Skill vs climatología reportado por horizonte
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Skill vs climatología reportado por horizonte

  Scenario: S6 — Documentación clara: horizonte > 12m = proyección condicional, no predicción
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Documentación clara: horizonte > 12m = proyección condicional, no predicción
