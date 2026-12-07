Feature: CHIRPS diario: leer el COG por ventana en vez del tif.gz completo

  Scenario: S1 — El loader de CHIRPS diario lee el COG por ventana y no descarga el fichero completo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El loader de CHIRPS diario lee el COG por ventana y no descarga el fichero completo

  Scenario: S2 — Igualdad celda a celda contra el tif.gz actual (tolerancia 0) sobre un mes completo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Igualdad celda a celda contra el tif.gz actual (tolerancia 0) sobre un mes completo

  Scenario: S3 — Bytes transferidos < 10 % del fichero, medidos con un servidor que cuenta respuestas Range
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Bytes transferidos < 10 % del fichero, medidos con un servidor que cuenta respuestas Range

  Scenario: S4 — La cache es idempotente y respeta cache_dir externo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then La cache es idempotente y respeta cache_dir externo

  Scenario: S5 — Los tests del contrato de descarga de mal-core (tests/test_download_contract.py) siguen verdes
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Los tests del contrato de descarga de mal-core (tests/test_download_contract.py) siguen verdes
