Feature: Formalizacion del BM para publicacion

  Scenario: S1 — Documento con notacion, estados, transiciones, priors y verosimilitud, supuestos y bibliografia, en docs/knowledge/
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Documento con notacion, estados, transiciones, priors y verosimilitud, supuestos y bibliografia, en docs/knowledge/

  Scenario: S2 — Tabla ecuacion -> funcion/fichero del codigo verificada: cada simbolo del documento existe en el codigo y viceversa
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Tabla ecuacion -> funcion/fichero del codigo verificada: cada simbolo del documento existe en el codigo y viceversa

  Scenario: S3 — Seccion de identificabilidad: que parametros no se pueden separar con los datos disponibles y que se hace al respecto
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Seccion de identificabilidad: que parametros no se pueden separar con los datos disponibles y que se hace al respecto

  Scenario: S4 — Seccion de falsabilidad: que resultado observado obligaria a cambiar el modelo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Seccion de falsabilidad: que resultado observado obligaria a cambiar el modelo

  Scenario: S5 — Las discrepancias con el feedback de los tutores quedan registradas y resueltas
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Las discrepancias con el feedback de los tutores quedan registradas y resueltas
