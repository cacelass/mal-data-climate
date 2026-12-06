Feature: Descarga por frente epidemico: los nodos cerrados no se piden

  Scenario: S1 — Un nodo solo se descarga si es alcanzable desde un nodo activo por la red de conectividad y su prioridad (riesgo x incertidumbre) supera un umbral configurable
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Un nodo solo se descarga si es alcanzable desde un nodo activo por la red de conectividad y su prioridad (riesgo x incertidumbre) supera un umbral configurable

  Scenario: S2 — Los nodos marcados como cerrados (sin casos y sin conectividad) no generan ninguna peticion: un test lo demuestra contando peticiones
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Los nodos marcados como cerrados (sin casos y sin conectividad) no generan ninguna peticion: un test lo demuestra contando peticiones

  Scenario: S3 — Se mide el ahorro frente a descargar el bbox completo en un caso sintetico con frente conocido y se reporta el numero
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Se mide el ahorro frente a descargar el bbox completo en un caso sintetico con frente conocido y se reporta el numero

  Scenario: S4 — El orden de expansion es reproducible y queda en el manifest: que nodo, por que y cuando
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El orden de expansion es reproducible y queda en el manifest: que nodo, por que y cuando
