Feature: Materializar los ficheros del manifest de datos con sha256 verificado

  Scenario: S1 — Los 5 datasets del manifest descargados y presentes en disco con sha256 coincidente con el manifest
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Los 5 datasets del manifest descargados y presentes en disco con sha256 coincidente con el manifest

  Scenario: S2 — CHIRPS 2019-2024 obtenido (arreglando la ruta COG del loader o vía alternativa documentada) o ausencia justificada por dataset con error literal
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then CHIRPS 2019-2024 obtenido (arreglando la ruta COG del loader o vía alternativa documentada) o ausencia justificada por dataset con error literal

  Scenario: S3 — Volumen total <= 10 GB verificado con du
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Volumen total <= 10 GB verificado con du

  Scenario: S4 — Manifiesto y catálogo (CAT-001) actualizados con hashes y fechas reales
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Manifiesto y catálogo (CAT-001) actualizados con hashes y fechas reales
