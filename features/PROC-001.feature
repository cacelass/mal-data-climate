Feature: Flujo de rama y PR para el trabajo externo

  Scenario: S1 — Politica documentada: rama, PR, revision y merge
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Politica documentada: rama, PR, revision y merge

  Scenario: S2 — los agentes nunca hacen push ni merge
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then los agentes nunca hacen push ni merge

  Scenario: S3 — Plantilla de PR con checklist (gate verde, criterios, evidencia, riesgos) y CI que la exige
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Plantilla de PR con checklist (gate verde, criterios, evidencia, riesgos) y CI que la exige

  Scenario: S4 — Un PR externo puede referenciar features del backlog y el arnes las marca y registra sin que el autor toque harness/
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Un PR externo puede referenciar features del backlog y el arnes las marca y registra sin que el autor toque harness/

  Scenario: S5 — Se documenta como revisar un PR que toca el BM en C++ (build y smoke)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Se documenta como revisar un PR que toca el BM en C++ (build y smoke)
