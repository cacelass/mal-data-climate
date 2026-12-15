Feature: Corrección de sesgo QM por bioma×mes de la activación antes que asimilación

  Scenario: S1 — QM-BC OOS de las probabilidades de activación Monte Carlo por bioma×mes con ΔCRPSS(BC vs crudo) reportado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then QM-BC OOS de las probabilidades de activación Monte Carlo por bioma×mes con ΔCRPSS(BC vs crudo) reportado

  Scenario: S2 — Particle filter solo se mantiene si ΔCRPSS(PF vs BC) >= 0.02 en leads 1-3 (kill-criterion en código)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Particle filter solo se mantiene si ΔCRPSS(PF vs BC) >= 0.02 en leads 1-3 (kill-criterion en código)

  Scenario: S3 — Fallback de covarianza climatológica anti-colapso para ensembles pequeños (El Gharamti 2024) si se implementa PF
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Fallback de covarianza climatológica anti-colapso para ensembles pequeños (El Gharamti 2024) si se implementa PF

  Scenario: S4 — Decisión documentada en docs/references/17-qm-bc.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Decisión documentada en docs/references/17-qm-bc.md
