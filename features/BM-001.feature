Feature: Frontera Python <-> C++ del simulador BM

  Scenario: S1 — Contrato documentado: entrada (matriz de transicion, estado inicial, parametros), salida (trayectorias, agregados, frames), formato de intercambio y semantica de unidades
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Contrato documentado: entrada (matriz de transicion, estado inicial, parametros), salida (trayectorias, agregados, frames), formato de intercambio y semantica de unidades

  Scenario: S2 — El pipeline Python invoca al BM por una unica frontera y un stub permite correr los tests sin el binario (CI sin C++)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El pipeline Python invoca al BM por una unica frontera y un stub permite correr los tests sin el binario (CI sin C++)

  Scenario: S3 — El build del BM es reproducible con un comando unico y su version queda registrada en el manifest de la simulacion
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El build del BM es reproducible con un comando unico y su version queda registrada en el manifest de la simulacion

  Scenario: S4 — Un test de humo compara stub y binario real sobre el mismo caso y verifica que el contrato se cumple
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Un test de humo compara stub y binario real sobre el mismo caso y verifica que el contrato se cumple

  Scenario: S5 — Se documenta que lado es dueno de que: el BM simula y visualiza, Python prepara y analiza
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Se documenta que lado es dueno de que: el BM simula y visualiza, Python prepara y analiza
