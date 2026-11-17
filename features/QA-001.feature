Feature: Batería de calidad en verde

  Scenario: S1 — make lint pasa sin errores
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then make lint pasa sin errores

  Scenario: S2 — make typecheck pasa con mypy --strict
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then make typecheck pasa con mypy --strict

  Scenario: S3 — make test pasa con cobertura >= 80%
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then make test pasa con cobertura >= 80%

  Scenario: S4 — ./init.sh termina con ENTORNO LISTO
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then ./init.sh termina con ENTORNO LISTO
