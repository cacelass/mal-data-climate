Feature: Techo de ejecucion medido: cuantos GB y horas cuesta un pais

  Scenario: S1 — Una tabla de coste por dataset (bytes en reposo, bytes transferidos por ventana, peticiones, horas con N workers) para Ghana y un pais de referencia, generada por un comando reproducible y versionada en docs/
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Una tabla de coste por dataset (bytes en reposo, bytes transferidos por ventana, peticiones, horas con N workers) para Ghana y un pais de referencia, generada por un comando reproducible y versionada en docs/

  Scenario: S2 — Cada cifra de la tabla sale de una ejecucion real sobre una muestra de N ventanas o de un calculo explicito con su fuente y fecha, y ninguna queda sin traza
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Cada cifra de la tabla sale de una ejecucion real sobre una muestra de N ventanas o de un calculo explicito con su fuente y fecha, y ninguna queda sin traza

  Scenario: S3 — El bucle de exploracion recibe un presupuesto en GB y horas, lo respeta y al agotarlo para y reporta que nodos quedaron sin datos
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then El bucle de exploracion recibe un presupuesto en GB y horas, lo respeta y al agotarlo para y reporta que nodos quedaron sin datos

  Scenario: S4 — La tabla decide que datasets no entran en alcance y por que, incluida la decision sobre datos de 30 m con historia (Landsat/Sentinel): coste frente a valor anadido
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then La tabla decide que datasets no entran en alcance y por que, incluida la decision sobre datos de 30 m con historia (Landsat/Sentinel): coste frente a valor anadido
