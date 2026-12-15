Feature: Capa de observación Sentinel-1 por depresión con desacuerdo entre proxies

  Scenario: S1 — Indicadores por depresión desde Sentinel-1 (DSWx-S1 30m u OPERA) y/o Dynamic World: onset, racha >=7-14d, nº activaciones/año, con cobertura y % bajo mínimo detectable reportados
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Indicadores por depresión desde Sentinel-1 (DSWx-S1 30m u OPERA) y/o Dynamic World: onset, racha >=7-14d, nº activaciones/año, con cobertura y % bajo mínimo detectable reportados

  Scenario: S2 — Matriz de desacuerdo GSW vs DW vs DSWx-S1 por bioma y columna proxy_agreement en la tabla de depresiones
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Matriz de desacuerdo GSW vs DW vs DSWx-S1 por bioma y columna proxy_agreement en la tabla de depresiones

  Scenario: S3 — Depresiones bajo el mínimo detectable marcadas explícitamente, nunca inventadas
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Depresiones bajo el mínimo detectable marcadas explícitamente, nunca inventadas

  Scenario: S4 — Uso como target de calibración/validación del modelo de activación documentado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Uso como target de calibración/validación del modelo de activación documentado
