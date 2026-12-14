Feature: Spike OLMoEarth v1.3 como proveedor unico de embeddings estaticos

  Scenario: S1 — Spike con un AOI de referencia: embeddings de OLMoEarth v1.3 para las celdas y comparacion contra las features propias en el baseline
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Spike con un AOI de referencia: embeddings de OLMoEarth v1.3 para las celdas y comparacion contra las features propias en el baseline

  Scenario: S2 — Se miden ahorro de bytes, memoria y latencia frente a las fuentes actuales
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Se miden ahorro de bytes, memoria y latencia frente a las fuentes actuales

  Scenario: S3 — Criterio de no-go explicito: si no bate o iguala al baseline con features propias, se descarta y se documenta por que
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Criterio de no-go explicito: si no bate o iguala al baseline con features propias, se descarta y se documenta por que

  Scenario: S4 — Queda documentado que variables no puede sustituir (clima, temperatura) y por que
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Queda documentado que variables no puede sustituir (clima, temperatura) y por que
