Feature: Estrategia de coste de la serie diaria (peticiones, no bytes)

  Scenario: S1 — El lector diario soporta N workers acotados y cachea por (celda, mes) en el cache_dir externo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El lector diario soporta N workers acotados y cachea por (celda, mes) en el cache_dir externo

  Scenario: S2 — El pentadal esta soportado como fuente alternativa y se documenta que se pierde de resolucion para el criterio de 7-14 dias
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El pentadal esta soportado como fuente alternativa y se documenta que se pierde de resolucion para el criterio de 7-14 dias

  Scenario: S3 — El muestreo de anos por celda es una opcion explicita y su impacto en el skill esta medido
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El muestreo de anos por celda es una opcion explicita y su impacto en el skill esta medido

  Scenario: S4 — El numero de peticiones por paquete queda instrumentado y reportado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El numero de peticiones por paquete queda instrumentado y reportado
