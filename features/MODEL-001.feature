Feature: Baseline entrenado y evaluado

  Scenario: S1 — make train se ejecuta sin errores y guarda el modelo en models/
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then make train se ejecuta sin errores y guarda el modelo en models/

  Scenario: S2 — Las métricas de validación quedan registradas y son reproducibles con seed fija
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Las métricas de validación quedan registradas y son reproducibles con seed fija

  Scenario: S3 — uv run python -m agents run ml check_overfitting no reporta sobreajuste sin explicar
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then uv run python -m agents run ml check_overfitting no reporta sobreajuste sin explicar

  Scenario: S4 — El resultado se compara con el umbral de SCOPE-001 y con el rango de RESEARCH-001
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El resultado se compara con el umbral de SCOPE-001 y con el rango de RESEARCH-001

  Scenario: S5 — make test pasa y la cobertura no baja
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then make test pasa y la cobertura no baja
