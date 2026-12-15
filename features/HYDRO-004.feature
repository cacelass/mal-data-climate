Feature: Forcing ET0 diario real desde NASA POWER (sin credenciales) para el balance hídrico

  Scenario: S1 — Descarga NASA POWER diaria sin credenciales para el AOI Kumasi (regional o por punto) con procedencia registrada (URL, fecha, variables, elevación)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Descarga NASA POWER diaria sin credenciales para el AOI Kumasi (regional o por punto) con procedencia registrada (URL, fecha, variables, elevación)

  Scenario: S2 — ET0 FAO-56 Penman-Monteith calculada con Tmax/Tmin/Tdew/RH/viento 2m/radiación reales y comparada con la ET0 Open-Meteo de HYDRO-003 (sesgo/RMSE reportados)
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then ET0 FAO-56 Penman-Monteith calculada con Tmax/Tmin/Tdew/RH/viento 2m/radiación reales y comparada con la ET0 Open-Meteo de HYDRO-003 (sesgo/RMSE reportados)

  Scenario: S3 — Forcing diario (P, ET0) enchufable en el balance de hydrology.py sin romper su API ni tests de HYDRO-002/003
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Forcing diario (P, ET0) enchufable en el balance de hydrology.py sin romper su API ni tests de HYDRO-002/003

  Scenario: S4 — Tests offline con fixture registrada (sin red en la suite) y skip si faltan datos
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Tests offline con fixture registrada (sin red en la suite) y skip si faltan datos

  Scenario: S5 — Limitaciones escritas: resolución MERRA-2 ~0,5° no es observación por depresión y GWET es salida de modelo, no target
    Given el sistema en su estado inicial
    When se ejecuta el comportamiento de esta feature
    Then Limitaciones escritas: resolución MERRA-2 ~0,5° no es observación por depresión y GWET es salida de modelo, no target
