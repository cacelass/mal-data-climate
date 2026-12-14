Feature: Resolución espacial honesta: variables topográficas derivadas vs DEM raw

  Scenario: S1 — Variables derivadas calculadas: pendiente, curvatura, TWI, área captación, distancia hidrológica, conectividad
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Variables derivadas calculadas: pendiente, curvatura, TWI, área captación, distancia hidrológica, conectividad

  Scenario: S2 — Modelo de activación usa variables derivadas, no solo DEM raw
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Modelo de activación usa variables derivadas, no solo DEM raw

  Scenario: S3 — Diferenciación explícita: depresión topográfica vs capacidad potencial vs acumulación real vs hábitat Anopheles
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Diferenciación explícita: depresión topográfica vs capacidad potencial vs acumulación real vs hábitat Anopheles

  Scenario: S4 — Documentación clara de limitaciones de resolución (5km CHIRPS vs 30m DEM)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Documentación clara de limitaciones de resolución (5km CHIRPS vs 30m DEM)

  Scenario: S5 — Tests validan degradación grácil de predicciones 30m a resolución climática
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Tests validan degradación grácil de predicciones 30m a resolución climática
