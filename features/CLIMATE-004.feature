Feature: HMM con estados latentes (monzón activo/break)

  Scenario: S1 — HMM con 2-4 estados latentes implementado en transition.py
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then HMM con 2-4 estados latentes implementado en transition.py

  Scenario: S2 — Estados latentes capturan ciclos activo/break mejor que bins observados
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Estados latentes capturan ciclos activo/break mejor que bins observados

  Scenario: S3 — Comparación OOS: HMM vs Markov crudo (CRPS por estado)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Comparación OOS: HMM vs Markov crudo (CRPS por estado)

  Scenario: S4 — Referencia en docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Referencia en docs/knowledge/references/1994_HUGHES_GUTTORP_NHMM.md
