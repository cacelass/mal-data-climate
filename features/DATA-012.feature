Feature: CHIRPS v3 en Ghana: loader por ventana, comparación v2-v3 y re-ejecución del incumbente

  Scenario: S1 — Loader CHIRPS v3 por ventana (COG global mensual o tif África) sin descargar ficheros globales enteros innecesarios, con procedencia y volumen <= presupuesto de datos
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Loader CHIRPS v3 por ventana (COG global mensual o tif África) sin descargar ficheros globales enteros innecesarios, con procedencia y volumen <= presupuesto de datos

  Scenario: S2 — Serie mensual Ghana 1982-2024 materializada en data/raw/chirps_v3/ con sha256 por fichero en el manifiesto de la feature
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Serie mensual Ghana 1982-2024 materializada en data/raw/chirps_v3/ con sha256 por fichero en el manifiesto de la feature

  Scenario: S3 — Comparación v2-vs-v3 por banda×mes: sesgo % medio, ratio de std, correlación de anomalías JJAS y hit-rate de terciles, sin gauges (consistencia interna, no validación absoluta)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Comparación v2-vs-v3 por banda×mes: sesgo % medio, ratio de std, correlación de anomalías JJAS y hit-rate de terciles, sin gauges (consistencia interna, no validación absoluta)

  Scenario: S4 — Incumbente MJ→JJAS (ATL3+ONI) re-ejecutado sobre predictando v3 con ranking de modelos re-derivado y decisión escrita en docs/references/26-chirps-v3.md
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Incumbente MJ→JJAS (ATL3+ONI) re-ejecutado sobre predictando v3 con ranking de modelos re-derivado y decisión escrita en docs/references/26-chirps-v3.md
