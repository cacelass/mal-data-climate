Feature: Sabor ENSO EP/CP e interacción con el Atlántico Niño en la lluvia de Ghana

  Scenario: S1 — Series Niño1+2 y Niño4 reales descargadas de CPC con procedencia (URL, fecha, sha256) a data/raw/enso/
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Series Niño1+2 y Niño4 reales descargadas de CPC con procedencia (URL, fecha, sha256) a data/raw/enso/

  Scenario: S2 — Clasificación EP/CP del DJF previo por gradiente Niño1+2−Niño4 con shrinkage por pocos eventos EP declarada
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Clasificación EP/CP del DJF previo por gradiente Niño1+2−Niño4 con shrinkage por pocos eventos EP declarada

  Scenario: S3 — Modelos con interacción ONI×ATL3 y ONI×CANI más coeficientes EP/CP separados evaluados walk-forward por bandas con ΔCRPSS vs ATL3+ONI agrupado
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Modelos con interacción ONI×ATL3 y ONI×CANI más coeficientes EP/CP separados evaluados walk-forward por bandas con ΔCRPSS vs ATL3+ONI agrupado

  Scenario: S4 — CRPSS estratificado por fase/sabor reportado tal cual y decisión de adopción escrita en docs/references/25-enso-flavors.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then CRPSS estratificado por fase/sabor reportado tal cual y decisión de adopción escrita en docs/references/25-enso-flavors.md
