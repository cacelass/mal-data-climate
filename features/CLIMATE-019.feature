Feature: Gradiente atlántico invernal y asimetría ENSO contra el incumbente ATL3+ONI

  Scenario: S1 — Gradiente invernal DJF/MAM construido desde OISST local etiquetado como proxy truncado (caja 40W-20E/10S-10N, no AMM/SSTID canónico)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Gradiente invernal DJF/MAM construido desde OISST local etiquetado como proxy truncado (caja 40W-20E/10S-10N, no AMM/SSTID canónico)

  Scenario: S2 — Walk-forward MJ→JJAS expansivo (test >=2001, n>=15) por bandas coastal/forest/savanna con ΔCRPSS vs ATL3+ONI y vs climatología reportado tal cual
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Walk-forward MJ→JJAS expansivo (test >=2001, n>=15) por bandas coastal/forest/savanna con ΔCRPSS vs ATL3+ONI y vs climatología reportado tal cual

  Scenario: S3 — Asimetría ONI+/ONI- e interacción ONI×ATL3 evaluadas en el mismo walk-forward
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Asimetría ONI+/ONI- e interacción ONI×ATL3 evaluadas en el mismo walk-forward

  Scenario: S4 — Gate pre-registrado aplicado en código: adoptar solo si ΔCRPSS>=+0.02 en coastal y forest sin degradar savanna, decisión escrita en docs/references/24-gradiente-invernal.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Gate pre-registrado aplicado en código: adoptar solo si ΔCRPSS>=+0.02 en coastal y forest sin degradar savanna, decisión escrita en docs/references/24-gradiente-invernal.md
