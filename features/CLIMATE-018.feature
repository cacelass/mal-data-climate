Feature: Validación EANI/CANI contra EOF y SST reales con decisión de gate

  Scenario: S1 — SST OISST real descargado con procedencia (URL PSL THREDDS, sha256, tamaño) y lado reproducible offline desde data/
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then SST OISST real descargado con procedencia (URL PSL THREDDS, sha256, tamaño) y lado reproducible offline desde data/

  Scenario: S2 — Correlaciones proxy-caja vs EOF (PC1∓PC3 del paper) reportadas para EANI y CANI (mensual y media MJ)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Correlaciones proxy-caja vs EOF (PC1∓PC3 del paper) reportadas para EANI y CANI (mensual y media MJ)

  Scenario: S3 — Walk-forward observado MJ→JJAS con lluvia CHIRPS real por bandas (incluida savanna) y ΔCRPSS de EANI/CANI/EANI+CANI vs ATL3+ONI reportado tal cual, negativos incluidos, sin barrido para buscar el signo favorable
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Walk-forward observado MJ→JJAS con lluvia CHIRPS real por bandas (incluida savanna) y ΔCRPSS de EANI/CANI/EANI+CANI vs ATL3+ONI reportado tal cual, negativos incluidos, sin barrido para buscar el signo favorable

  Scenario: S4 — Sin fuga temporal (climatología SST expansiva por split, años imputados excluidos del score)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Sin fuga temporal (climatología SST expansiva por split, años imputados excluidos del score)

  Scenario: S5 — Decisión de gate registrada: no adoptar EANI-proxy MJ→JJAS (Δ sur negativo), ATL3+ONI donde bate a climatología y climatología en savanna
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Decisión de gate registrada: no adoptar EANI-proxy MJ→JJAS (Δ sur negativo), ATL3+ONI donde bate a climatología y climatología en savanna

  Scenario: S6 — docs/references/16-eani-cani.md actualizado con procedencia, tabla proxy-EOF y tabla Δ real
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then docs/references/16-eani-cani.md actualizado con procedencia, tabla proxy-EOF y tabla Δ real
