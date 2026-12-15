Feature: Hindcast real ejecutado y reportado: degradación a climatología si S<0.05

  Scenario: S1 — Hindcast walk-forward ejecutado sobre precipitación CHIRPS real (caché .npy 2000-2018, hashes por fichero) y ONI real de NOAA con procedencia y sha256 en el JSON
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Hindcast walk-forward ejecutado sobre precipitación CHIRPS real (caché .npy 2000-2018, hashes por fichero) y ONI real de NOAA con procedencia y sha256 en el JSON

  Scenario: S2 — Sin fuga temporal: train<origin, relleno LOCF solo-pasado y casos imputados excluidos del score documentados
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Sin fuga temporal: train<origin, relleno LOCF solo-pasado y casos imputados excluidos del score documentados

  Scenario: S3 — CRPS y skill S por horizonte (1,3,6,12,24m), banda latitudinal y estación con IC95 por block bootstrap, reportados tal cual (negativos incluidos)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then CRPS y skill S por horizonte (1,3,6,12,24m), banda latitudinal y estación con IC95 por block bootstrap, reportados tal cual (negativos incluidos)

  Scenario: S4 — PIT de calibración presente
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then PIT de calibración presente

  Scenario: S5 — models/baseline_metrics_real.json con source real y procedencia completa (huecos, URL ONI, intento 2019-2024 con 404)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then models/baseline_metrics_real.json con source real y procedencia completa (huecos, URL ONI, intento 2019-2024 con 404)

  Scenario: S6 — Decisión de gate registrada: con S global -0,053 < 0.05 se degrada a climatología para activación mensual hasta que predictores (EANI/SEAS5-BCSD) demuestren S>0
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Decisión de gate registrada: con S global -0,053 < 0.05 se degrada a climatología para activación mensual hasta que predictores (EANI/SEAS5-BCSD) demuestren S>0
