Feature: Adaptar En-Peu a charcas: lamina de agua en depresiones, no inundacion urbana

  Scenario: S1 — Inventario de las variables de En-Peu clasificado en reutilizable, sustituible o inaplicable a charcas, con justificacion por variable
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Inventario de las variables de En-Peu clasificado en reutilizable, sustituible o inaplicable a charcas, con justificacion por variable

  Scenario: S2 — Dataset de entrenamiento construido desde las depresiones a 30 m con target de profundidad y duracion y features de terreno, reproducible y versionado por hash
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Dataset de entrenamiento construido desde las depresiones a 30 m con target de profundidad y duracion y features de terreno, reproducible y versionado por hash

  Scenario: S3 — Baseline trivial declarado antes de modelar y comparado con RF y GBM (R2, RMSE, MAE) con validacion espacial por bloques, no aleatoria
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Baseline trivial declarado antes de modelar y comparado con RF y GBM (R2, RMSE, MAE) con validacion espacial por bloques, no aleatoria

  Scenario: S4 — Importancia de variables y PDP sobre el modelo adaptado, con veredicto explicito sobre si aporta frente a la regla fisica de la depresion
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Importancia de variables y PDP sobre el modelo adaptado, con veredicto explicito sobre si aporta frente a la regla fisica de la depresion

  Scenario: S5 — Atribucion a ANFAIA/En-Peu y decision de licencia registradas en references/, dejando claro que se reutiliza el metodo y no el codigo
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Atribucion a ANFAIA/En-Peu y decision de licencia registradas en references/, dejando claro que se reutiliza el metodo y no el codigo
