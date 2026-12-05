Feature: Bucle de exploracion por punto: semilla, pull, piso, evalua, expande

  Scenario: S1 — Dado un punto semilla y un radio, una iteracion descarga solo la ventana necesaria y produce la lista de depresiones detectadas dentro (mas de una por lectura)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Dado un punto semilla y un radio, una iteracion descarga solo la ventana necesaria y produce la lista de depresiones detectadas dentro (mas de una por lectura)

  Scenario: S2 — La evaluacion produce CRPS/Brier del punto contra climatologia y el gate de SCOPE-001 se puede calcular sobre los puntos visitados
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then La evaluacion produce CRPS/Brier del punto contra climatologia y el gate de SCOPE-001 se puede calcular sobre los puntos visitados

  Scenario: S3 — Las propuestas de expansion salen de tres modos: vecinos ya en la ventana, nodos senalados por el ABM y mayor incertidumbre del modelo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Las propuestas de expansion salen de tres modos: vecinos ya en la ventana, nodos senalados por el ABM y mayor incertidumbre del modelo

  Scenario: S4 — El bucle respeta un presupuesto de bytes y de tiempo y se detiene cuando se agota o cuando el skill deja de mejorar
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El bucle respeta un presupuesto de bytes y de tiempo y se detiene cuando se agota o cuando el skill deja de mejorar

  Scenario: S5 — El estado de la exploracion (pool, puntos visitados, skill) es persistente y reanudable
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El estado de la exploracion (pool, puntos visitados, skill) es persistente y reanudable
