Feature: Piloto embeddings fundacionales con lectura real, stats-pooling y split espacial

  Scenario: S1 — Lectura real por rangos (zarr/obstore en extra opcional) de un AOI acotado (~2000 km2) registrando bytes leídos
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Lectura real por rangos (zarr/obstore en extra opcional) de un AOI acotado (~2000 km2) registrando bytes leídos

  Scenario: S2 — Stats-pooling (min/max/mean/std) por polígono de depresión, nunca media sola
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Stats-pooling (min/max/mean/std) por polígono de depresión, nunca media sola

  Scenario: S3 — Evaluación con split espacial por bioma/región (nunca aleatorio) reportando gap random-vs-espacial
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Evaluación con split espacial por bioma/región (nunca aleatorio) reportando gap random-vs-espacial

  Scenario: S4 — Adopción solo si ΔBrier/AUC espacial >= 0.03 sobre baseline topográfico+GSW, si no se descarta y queda el NO-GO
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Adopción solo si ΔBrier/AUC espacial >= 0.03 sobre baseline topográfico+GSW, si no se descarta y queda el NO-GO
