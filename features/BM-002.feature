Feature: Visualizacion incremental: el BM emite frames mientras simula

  Scenario: S1 — El BM emite frames y progreso de forma incremental y el consumidor Python los recibe sin esperar al final de la simulacion
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El BM emite frames y progreso de forma incremental y el consumidor Python los recibe sin esperar al final de la simulacion

  Scenario: S2 — Cada frame va asociado a su paso temporal y el conjunto queda descrito en un manifest (ruta, paso, checksum)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Cada frame va asociado a su paso temporal y el conjunto queda descrito en un manifest (ruta, paso, checksum)

  Scenario: S3 — Existe un modo headless sin ventana que produce los frames para CI y servidor
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Existe un modo headless sin ventana que produce los frames para CI y servidor

  Scenario: S4 — La visualizacion no altera el resultado: mismo estado final con y sin frames
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then La visualizacion no altera el resultado: mismo estado final con y sin frames
